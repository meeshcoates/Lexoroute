from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any

from neo4j import AsyncGraphDatabase, AsyncDriver

from app.config import settings
from app.models.etymology import (
    DerivationEvent,
    EtymologyNode,
    EtymologyResponse,
    FamilyEntry,
    FamilyResponse,
    GraphEdge,
    GraphNode,
    GraphResponse,
)

log = logging.getLogger(__name__)

# Bumped whenever expansion logic changes meaningfully, forcing a one-time
# re-expansion of every existing ConceptGroup.
#   v2 = atlas mode (all languages, no shared-ancestry filter, Wikidata labels)
#   v3 = concept disambiguation fix (avoid proper-noun decoys e.g. 'meat'→Meath)
#   v4 = search-ranked exact aliases + Wiktionary translation subpages/variants
EXPAND_VERSION = 4

# Phase 2/3: schema version for graph snapshots.
# Bumped when the query-scoped snapshot model changes. Snapshots below this
# are ignored by get_graph / get_family_v2.
#   v1 = Phase-2 query-scoped snapshot (lemma/lang/coords/era/source)
#   v2 = Phase-3 persistence: IPA / transliteration / gloss / node+edge
#        confidence / edge source / n-ary derivation events now round-trip,
#        so a cache hit returns the same data as the first fetch.
GRAPH_SCHEMA_VERSION = settings.graph_schema_version

# Single source of truth for the current (Phase-2/3) Neo4j constraints.
# Used by init_constraints (startup) and the reset_graph dev script so the
# schema can never drift between the two. (migrate_constraints predates this
# and is now superseded by reset_graph for fresh setups.)
GRAPH_CONSTRAINTS: list[tuple[str, str]] = [
    # Canonical node — keyed by blake2b identity hash.
    (
        "etym_node_id",
        "CREATE CONSTRAINT etym_node_id IF NOT EXISTS "
        "FOR (n:EtymNode) REQUIRE n.id IS UNIQUE",
    ),
    # Query snapshot — `mode` keeps etymology / atlas / cognate results from
    # colliding. (`sense_id` is added in Phase 4.)
    (
        "query_unique_v2",
        "CREATE CONSTRAINT query_unique_v2 IF NOT EXISTS "
        "FOR (q:Query) REQUIRE (q.word, q.lang, q.source, q.mode) IS NODE KEY",
    ),
    (
        "concept_group_key_v2",
        "CREATE CONSTRAINT concept_group_key_v2 IF NOT EXISTS "
        "FOR (cg:ConceptGroup) "
        "REQUIRE (cg.primary_word, cg.primary_lang, cg.source, cg.mode) IS NODE KEY",
    ),
]


# ---------------------------------------------------------------------------
# Phase-2/3 snapshot (de)serialization — pure helpers, Neo4j-free so the
# field contract is unit-testable without a live database. The Cypher in
# store_graph / get_graph must keep the property NAMES below in lockstep;
# a live store→get round-trip is the only check that covers that glue.
# ---------------------------------------------------------------------------

def _snap_node_props(n: GraphNode, *, is_root: bool) -> dict[str, Any]:
    return {
        "node_id": n.id,
        "lemma": n.lemma,
        "language": n.language,
        "lang_code": n.lang_code,
        "language_qid": n.language_qid,
        "lat": n.coordinates[0] if n.coordinates else None,
        "lng": n.coordinates[1] if n.coordinates else None,
        "era": n.era,
        "source_str": n.source,
        # Phase 3 lexical metadata + confidence.
        "ipa": n.ipa,
        "transliteration": n.transliteration,
        "gloss": n.gloss,
        "confidence": n.confidence,
        "is_root": is_root,
    }


def _snap_edge_props(e: GraphEdge, query_id: str) -> dict[str, Any]:
    return {
        "src_id": e.source_id,
        "tgt_id": e.target_id,
        "query_id": query_id,
        "relation": e.relation,
        "citation": e.citation,
        # Phase 3: which source contributed the edge, and its confidence.
        "source": e.source,
        "confidence": e.confidence,
    }


def _events_to_json(events: list[DerivationEvent]) -> str:
    """Serialize n-ary derivation events for storage on the Query node.

    Events are query-scoped and reference canonical EtymNode ids (which are
    stable and present among the snapshot nodes), so a JSON blob on the Query
    node round-trips them exactly without a separate event graph model (that is
    Phase-5 territory)."""
    return json.dumps([e.model_dump() for e in events], ensure_ascii=False)


def _coalesce_confidence(value: Any) -> float:
    return float(value) if value is not None else 1.0


def _graph_from_snapshot(
    word: str,
    node_rows: list[dict[str, Any]],
    edge_rows: list[dict[str, Any]],
    events_json: str | None,
) -> GraphResponse:
    """Rebuild a GraphResponse from materialized snapshot rows.

    `node_rows`: dicts shaped like {"sn": <HAS_SNAP_NODE props>, "node_id": str}.
    `edge_rows`: dicts with source_id/target_id/relation/citation/source/confidence.
    `events_json`: the Query node's events_json (or None).
    """
    nodes: list[GraphNode] = []
    root_ids: list[str] = []
    for r in node_rows:
        sn = r["sn"]
        nid = r["node_id"]
        lat, lng = sn.get("lat"), sn.get("lng")
        nodes.append(GraphNode(
            id=nid,
            lemma=sn["lemma"],
            language=sn["language"],
            language_qid=sn.get("language_qid"),
            lang_code=sn.get("lang_code"),
            coordinates=(lat, lng) if lat is not None else None,
            era=sn.get("era"),
            source=sn["source_str"],
            ipa=sn.get("ipa"),
            transliteration=sn.get("transliteration"),
            gloss=sn.get("gloss"),
            confidence=_coalesce_confidence(sn.get("confidence")),
        ))
        if sn.get("is_root"):
            root_ids.append(nid)

    edges = [
        GraphEdge(
            source_id=r["source_id"],
            target_id=r["target_id"],
            relation=r.get("relation") or "inherited",
            citation=r.get("citation"),
            source=r.get("source"),
            confidence=_coalesce_confidence(r.get("confidence")),
        )
        for r in edge_rows
    ]

    events = [DerivationEvent(**ev) for ev in json.loads(events_json or "[]")]

    return GraphResponse(
        word=word,
        nodes=nodes,
        edges=edges,
        root_ids=root_ids,
        node_count=len(nodes),
        events=events,
    )


# ---------------------------------------------------------------------------
# Legacy tree-cache helpers (used by the v1 /api/etymology endpoint only)
# ---------------------------------------------------------------------------

def _key(lemma: str, language_qid: str) -> str:
    return f"{lemma.lower().strip()}::{language_qid}"


def _node_props(node: EtymologyNode) -> dict[str, Any]:
    return {
        "key": _key(node.lemma, node.language_qid),
        "id": node.id,
        "lemma": node.lemma,
        "language": node.language,
        "language_qid": node.language_qid,
        "era": node.era,
        "source": node.source,
        "historical_note": node.historical_note,
        "lat": node.coordinates[0] if node.coordinates else None,
        "lng": node.coordinates[1] if node.coordinates else None,
    }


def _flatten(node: EtymologyNode, parent_key: str | None = None) -> tuple[list[dict], list[dict]]:
    """Recursively collect all nodes and edges from a tree."""
    nodes: list[dict] = []
    edges: list[dict] = []
    key = _key(node.lemma, node.language_qid)
    nodes.append(_node_props(node))
    # Skip self-loops (a node whose parent shares its lemma+qid) — they create
    # cycles in the global EtymNode graph and crash the recursive reader.
    if parent_key and parent_key != key:
        edges.append({"child_key": key, "parent_key": parent_key})
    for child in node.children:
        n, e = _flatten(child, key)
        nodes.extend(n)
        edges.extend(e)
    return nodes, edges


def _count(node: EtymologyNode) -> int:
    return 1 + sum(_count(c) for c in node.children)


class GraphCache:
    def __init__(self, uri: str, username: str, password: str, database: str = "neo4j") -> None:
        self._driver: AsyncDriver = AsyncGraphDatabase.driver(uri, auth=(username, password))
        self._db = database

    # -----------------------------------------------------------------------
    # Schema / constraint management
    # -----------------------------------------------------------------------

    async def init_constraints(self) -> None:
        """Create Phase-2 constraints; fail loudly if old Phase-1 constraints are still present.

        Old constraints (`etym_node_key`, `query_unique`, `concept_group_key`) must be
        removed by running `python -m app.scripts.migrate_constraints` before deploying
        Phase-2 code against a live database.
        """
        async with self._driver.session(database=self._db) as session:
            # Detect stale Phase-1 constraints.
            result = await session.run(
                "SHOW CONSTRAINTS YIELD name "
                "WHERE name IN ['etym_node_key', 'query_unique', 'concept_group_key'] "
                "RETURN name"
            )
            stale = [r["name"] async for r in result]

        if stale:
            msg = (
                f"Stale Phase-1 constraints detected: {stale}. "
                "Run `python -m app.scripts.migrate_constraints` before starting the app."
            )
            if settings.bypass_legacy_cache:
                log.warning("graph_cache: %s (bypass_legacy_cache=True, continuing)", msg)
            else:
                raise RuntimeError(msg)

        async with self._driver.session(database=self._db) as session:
            for _name, cypher in GRAPH_CONSTRAINTS:
                await session.run(cypher)

    # -----------------------------------------------------------------------
    # Phase-2 graph snapshot read/write
    # -----------------------------------------------------------------------

    async def store_graph(
        self,
        word: str,
        lang: str,
        source: str,
        graph: GraphResponse,
        mode: str = "etymology",
    ) -> None:
        """Persist a query-scoped graph snapshot using the Phase-2 model.

        Graph model:
          (:EtymNode {id})                 — canonical node, identity only
          (:Query {word, lang, source, mode, schema_version, query_id, events_json})
            -[:HAS_SNAP_NODE {lemma, language, lang_code, language_qid,
                              lat, lng, era, source_str, is_root,
                              ipa, transliteration, gloss, confidence}]->
            (:EtymNode)
          (:EtymNode)-[:SNAP_EDGE {query_id, relation, citation,
                                   source, confidence}]->(:EtymNode)

        Phase 3: the snap-node metadata, edge source/confidence and the n-ary
        derivation events (events_json on the Query) are persisted so a cache
        hit returns byte-identical data to the originating fetch.
        """
        if settings.bypass_legacy_cache:
            return

        query_id = str(uuid.uuid4())
        root_id_set = set(graph.root_ids)

        snap_nodes = [_snap_node_props(n, is_root=n.id in root_id_set) for n in graph.nodes]
        snap_edges = [_snap_edge_props(e, query_id) for e in graph.edges]
        events_json = _events_to_json(graph.events)

        async def _write(tx) -> None:
            # Merge canonical EtymNode by blake2b id (identity only).
            await tx.run(
                "UNWIND $nodes AS n MERGE (:EtymNode {id: n.node_id})",
                nodes=snap_nodes,
            )
            # Delete stale SNAP_EDGE rels from the *previous* snapshot for this query
            # before overwriting query_id. Each store_graph generates a fresh query_id,
            # so these rels are unreachable after the update — clean them now.
            await tx.run(
                """
                OPTIONAL MATCH (q:Query {word: $word, lang: $lang, source: $source, mode: $mode})
                WHERE q.query_id IS NOT NULL
                WITH q.query_id AS old_qid
                WHERE old_qid IS NOT NULL
                MATCH (src:EtymNode)-[se:SNAP_EDGE {query_id: old_qid}]->()
                DELETE se
                """,
                word=word, lang=lang, source=source, mode=mode,
            )
            # Merge/update the Query node (idempotent on re-run).
            await tx.run(
                """
                MERGE (q:Query {word: $word, lang: $lang, source: $source, mode: $mode})
                ON CREATE SET q.created_at = datetime(),
                              q.query_id = $query_id,
                              q.schema_version = $sv,
                              q.events_json = $events_json
                ON MATCH SET  q.query_id = $query_id,
                              q.schema_version = $sv,
                              q.events_json = $events_json
                """,
                word=word, lang=lang, source=source, mode=mode,
                query_id=query_id, sv=GRAPH_SCHEMA_VERSION, events_json=events_json,
            )
            # Delete stale HAS_SNAP_NODE rels so a re-fetch replaces them cleanly.
            await tx.run(
                """
                MATCH (q:Query {word: $word, lang: $lang, source: $source, mode: $mode})
                      -[old:HAS_SNAP_NODE]->()
                DELETE old
                """,
                word=word, lang=lang, source=source, mode=mode,
            )
            await tx.run(
                """
                UNWIND $nodes AS sn
                MATCH (q:Query {word: $word, lang: $lang, source: $source, mode: $mode})
                MATCH (n:EtymNode {id: sn.node_id})
                CREATE (q)-[:HAS_SNAP_NODE {
                    lemma: sn.lemma,
                    language: sn.language,
                    lang_code: sn.lang_code,
                    language_qid: sn.language_qid,
                    lat: sn.lat,
                    lng: sn.lng,
                    era: sn.era,
                    source_str: sn.source_str,
                    is_root: sn.is_root,
                    ipa: sn.ipa,
                    transliteration: sn.transliteration,
                    gloss: sn.gloss,
                    confidence: sn.confidence
                }]->(n)
                """,
                nodes=snap_nodes, word=word, lang=lang, source=source, mode=mode,
            )
            # Upsert query-scoped edges between canonical EtymNodes.
            if snap_edges:
                await tx.run(
                    """
                    UNWIND $edges AS e
                    MATCH (src:EtymNode {id: e.src_id})
                    MATCH (tgt:EtymNode {id: e.tgt_id})
                    MERGE (src)-[r:SNAP_EDGE {query_id: e.query_id}]->(tgt)
                    ON CREATE SET r.relation = e.relation, r.citation = e.citation,
                                  r.source = e.source, r.confidence = e.confidence
                    """,
                    edges=snap_edges,
                )

        async with self._driver.session(database=self._db) as session:
            await session.execute_write(_write)

    async def get_graph(
        self,
        word: str,
        lang: str,
        source: str,
        mode: str = "etymology",
    ) -> GraphResponse | None:
        """Retrieve a query-scoped graph snapshot.

        Returns None when:
        - No snapshot exists for (word, lang, source, mode)
        - The snapshot's schema_version is below GRAPH_SCHEMA_VERSION
        - bypass_legacy_cache is True
        """
        if settings.bypass_legacy_cache:
            return None

        async with self._driver.session(database=self._db) as session:
            result = await session.run(
                """
                MATCH (q:Query {word: $word, lang: $lang, source: $source, mode: $mode})
                WHERE q.schema_version >= $min_sv
                MATCH (q)-[sn:HAS_SNAP_NODE]->(n:EtymNode)
                RETURN q.query_id AS query_id, q.events_json AS events_json,
                       properties(sn) AS sn, n.id AS node_id
                """,
                # NB: `properties(sn)` — NOT bare `sn`. result.data() materializes a
                # relationship as a (start, type, end) tuple and DROPS its
                # properties; properties(sn) returns a map that data() gives back as
                # a dict. Verified by a live store→get round-trip.
                word=word, lang=lang, source=source, mode=mode,
                min_sv=GRAPH_SCHEMA_VERSION,
            )
            node_records = await result.data()

        if not node_records:
            return None

        query_id: str = node_records[0]["query_id"]
        events_json: str | None = node_records[0].get("events_json")

        async with self._driver.session(database=self._db) as session:
            result = await session.run(
                """
                MATCH (src:EtymNode)-[se:SNAP_EDGE {query_id: $query_id}]->(tgt:EtymNode)
                RETURN src.id AS source_id, tgt.id AS target_id,
                       se.relation AS relation, se.citation AS citation,
                       se.source AS source, se.confidence AS confidence
                """,
                query_id=query_id,
            )
            edge_records = await result.data()

        return _graph_from_snapshot(word, node_records, edge_records, events_json)

    # -----------------------------------------------------------------------
    # Cognate detection — internal only (user-facing Cognate Family disabled until Phase 4)
    # -----------------------------------------------------------------------

    async def shares_ancestry(
        self, word1: str, lang1: str, word2: str, lang2: str, source: str,
        mode: str = "etymology",
    ) -> bool:
        """Return True if the two queries share at least one canonical EtymNode.

        Uses the Phase-2 HAS_SNAP_NODE membership intersection so scoping is
        per-query and the result is never polluted by unrelated cached words.
        Only valid for snapshots at or above GRAPH_SCHEMA_VERSION.

        NOTE: user-facing Cognate Family mode stays disabled until Phase 4
        (sense_key = sense:none means unrelated homographs share a provisional
        canonical id, so false positives are possible).
        """
        if settings.bypass_legacy_cache:
            return False

        async with self._driver.session(database=self._db) as session:
            result = await session.run(
                """
                MATCH (q1:Query {word: $word1, lang: $lang1, source: $source, mode: $mode})
                WHERE q1.schema_version >= $min_sv
                MATCH (q2:Query {word: $word2, lang: $lang2, source: $source, mode: $mode})
                WHERE q2.schema_version >= $min_sv
                MATCH (q1)-[:HAS_SNAP_NODE]->(n:EtymNode)<-[:HAS_SNAP_NODE]-(q2)
                RETURN true AS shared
                LIMIT 1
                """,
                word1=word1, lang1=lang1, word2=word2, lang2=lang2,
                source=source, mode=mode, min_sv=GRAPH_SCHEMA_VERSION,
            )
            record = await result.single()
            return record is not None

    # -----------------------------------------------------------------------
    # Family (v2) — gated on schema_version
    # -----------------------------------------------------------------------

    async def get_family_v2(
        self, word: str, lang: str, source: str, mode: str = "etymology"
    ) -> FamilyResponse | None:
        """Read the Cognate Family for a word — Phase-2 returns nothing by design.

        The roadmap (Phase 2b) requires the family read path to serve nothing for
        stale/below-version data and keeps Cognate Family user-facing-disabled
        until Phase 4. So this NEVER falls back to the legacy tree reader
        (`self.get()` walks HAS_ROOT/DERIVED_FROM v1 data, which would re-serve the
        polluted tree cache the v2 model exists to escape).

        Background expansion is off during Phases 1–3 (roadmap 1e), so no v2
        ConceptGroup / family snapshots are ever produced — the only honest answer
        is None, and the endpoint serves 404.

        Phase 4 rewrites this method as a native graph-aware family renderer that
        projects from HAS_SNAP_NODE / SNAP_EDGE snapshots (FamilyEntry will carry
        graph data, not the legacy EtymologyResponse tree).
        """
        return None

    # -----------------------------------------------------------------------
    # Legacy tree-cache (v1 /api/etymology endpoint; kept until Phase 5 retirement)
    # -----------------------------------------------------------------------

    async def get(self, word: str, lang: str, source: str) -> EtymologyResponse | None:
        async with self._driver.session(database=self._db) as session:
            # Fetch all nodes in the subtree
            node_result = await session.run(
                """
                MATCH (q:Query {word: $word, lang: $lang, source: $source})-[:HAS_ROOT]->(root:EtymNode)
                MATCH (root)<-[:DERIVED_FROM*0..20]-(n:EtymNode)
                RETURN DISTINCT
                    q.story   AS story,
                    root.key  AS root_key,
                    n { .* }  AS props
                """,
                word=word, lang=lang, source=source,
            )
            node_records = await node_result.data()

        if not node_records:
            return None

        story: str | None = node_records[0]["story"]
        root_key: str = node_records[0]["root_key"]
        nodes_by_key: dict[str, dict] = {r["props"]["key"]: r["props"] for r in node_records}
        all_keys = list(nodes_by_key.keys())

        async with self._driver.session(database=self._db) as session:
            # Fetch edges between the subtree nodes.
            edge_result = await session.run(
                """
                UNWIND $keys AS k
                MATCH (child:EtymNode {key: k})-[:DERIVED_FROM]->(parent:EtymNode)
                WHERE parent.key IN $keys
                RETURN child.key AS child_key, parent.key AS parent_key
                """,
                keys=all_keys,
            )
            edge_records = await edge_result.data()

        # parent_key → [child_key, ...]
        children_map: dict[str, list[str]] = {}
        for r in edge_records:
            children_map.setdefault(r["parent_key"], []).append(r["child_key"])

        # The global EtymNode graph can contain cycles and diamonds. Build each
        # node at most once so the reader terminates and stays linear.
        built: set[str] = set()

        def build(key: str) -> EtymologyNode:
            built.add(key)
            p = nodes_by_key[key]
            lat, lng = p.get("lat"), p.get("lng")
            children = [
                build(ck)
                for ck in children_map.get(key, [])
                if ck not in built and ck in nodes_by_key
            ]
            return EtymologyNode(
                id=p["id"],
                lemma=p["lemma"],
                language=p["language"],
                language_qid=p["language_qid"],
                era=p.get("era"),
                coordinates=(lat, lng) if lat is not None else None,
                source=p["source"],
                historical_note=p.get("historical_note"),
                children=children,
            )

        root = build(root_key)
        return EtymologyResponse(word=word, root=root, node_count=_count(root), story=story)

    async def store(self, word: str, lang: str, source: str, response: EtymologyResponse) -> None:
        nodes, edges = _flatten(response.root)
        root_key = _key(response.root.lemma, response.root.language_qid)

        async def _write(tx) -> None:
            await tx.run(
                "UNWIND $nodes AS p MERGE (n:EtymNode {key: p.key}) ON CREATE SET n = p",
                nodes=nodes,
            )
            if edges:
                await tx.run(
                    """
                    UNWIND $edges AS e
                    MATCH (child:EtymNode {key: e.child_key})
                    MATCH (parent:EtymNode {key: e.parent_key})
                    MERGE (child)-[:DERIVED_FROM]->(parent)
                    """,
                    edges=edges,
                )
            await tx.run(
                """
                MERGE (q:Query {word: $word, lang: $lang, source: $source})
                ON CREATE SET q.created_at = datetime(), q.story = $story
                WITH q
                MATCH (root:EtymNode {key: $root_key})
                MERGE (q)-[:HAS_ROOT]->(root)
                """,
                word=word, lang=lang, source=source,
                story=response.story, root_key=root_key,
            )

        async with self._driver.session(database=self._db) as session:
            await session.execute_write(_write)

    # -----------------------------------------------------------------------
    # Expansion helpers (unchanged from Phase 1)
    # -----------------------------------------------------------------------

    async def should_expand(self, word: str, lang: str, source: str) -> bool:
        async with self._driver.session(database=self._db) as session:
            result = await session.run(
                """
                MATCH (cg:ConceptGroup {primary_word: $word, primary_lang: $lang, source: $source})
                OPTIONAL MATCH (cg)-[r:INCLUDES {is_primary: false}]->(q:Query)
                RETURN cg.status AS status,
                       coalesce(cg.expanded_at, 0) AS expanded_at,
                       coalesce(cg.expand_version, 0) AS version,
                       count(r) AS found_count
                """,
                word=word, lang=lang, source=source,
            )
            record = await result.single()

        if record is None:
            return True
        if record["status"] == "expanding":
            return False
        if record["version"] != EXPAND_VERSION:
            return True
        if record["found_count"] == 0:
            age_ms = time.time() * 1000 - (record["expanded_at"] or 0)
            return age_ms > 86_400_000
        return False

    async def init_concept_group(self, word: str, lang: str, source: str) -> None:
        async with self._driver.session(database=self._db) as session:
            await session.run(
                """
                MERGE (cg:ConceptGroup {primary_word: $word, primary_lang: $lang, source: $source})
                ON CREATE SET cg.created_at = datetime()
                SET cg.status = 'expanding'
                WITH cg
                OPTIONAL MATCH (cg)-[stale:INCLUDES {is_primary: false}]->()
                DELETE stale
                WITH cg
                MATCH (q:Query {word: $word, lang: $lang, source: $source})
                MERGE (cg)-[:INCLUDES {is_primary: true}]->(q)
                """,
                word=word, lang=lang, source=source,
            )

    async def add_to_concept_group(
        self, primary_word: str, primary_lang: str, source: str, word: str, lang: str
    ) -> None:
        async with self._driver.session(database=self._db) as session:
            await session.run(
                """
                MATCH (cg:ConceptGroup {primary_word: $primary_word, primary_lang: $primary_lang, source: $source})
                MATCH (q:Query {word: $word, lang: $lang, source: $source})
                MERGE (cg)-[:INCLUDES {is_primary: false}]->(q)
                """,
                primary_word=primary_word, primary_lang=primary_lang,
                source=source, word=word, lang=lang,
            )

    async def finish_concept_group(self, word: str, lang: str, source: str) -> None:
        async with self._driver.session(database=self._db) as session:
            await session.run(
                """
                MATCH (cg:ConceptGroup {primary_word: $word, primary_lang: $lang, source: $source})
                OPTIONAL MATCH (cg)-[r:INCLUDES {is_primary: false}]->(q:Query)
                WITH cg, count(r) AS found
                SET cg.status = 'done', cg.found_count = found,
                    cg.expanded_at = $ts, cg.expand_version = $version
                """,
                word=word, lang=lang, source=source,
                ts=int(time.time() * 1000), version=EXPAND_VERSION,
            )

    async def record_search(self, word: str, lang: str, source: str) -> None:
        async with self._driver.session(database=self._db) as session:
            await session.run(
                """
                MERGE (q:Query {word: $word, lang: $lang, source: $source})
                ON CREATE SET q.created_at = datetime()
                SET q.searched_at = datetime(),
                    q.search_count = coalesce(q.search_count, 0) + 1
                """,
                word=word, lang=lang, source=source,
            )

    async def record_search_v2(
        self, word: str, lang: str, source: str, mode: str = "etymology"
    ) -> None:
        """Record a user-initiated v2 search on the mode-keyed Query node."""
        async with self._driver.session(database=self._db) as session:
            await session.run(
                """
                MERGE (q:Query {word: $word, lang: $lang, source: $source, mode: $mode})
                ON CREATE SET q.created_at = datetime()
                SET q.searched_at = datetime(),
                    q.search_count = coalesce(q.search_count, 0) + 1
                """,
                word=word, lang=lang, source=source, mode=mode,
            )

    async def get_recent(self, limit: int = 12) -> list[dict]:
        """Most recently searched distinct words (newest first), excluding LLM lookups."""
        async with self._driver.session(database=self._db) as session:
            result = await session.run(
                """
                MATCH (q:Query)
                WHERE q.searched_at IS NOT NULL AND q.source <> 'llm'
                WITH q ORDER BY q.searched_at DESC
                WITH q.word AS word, head(collect(q)) AS rq
                RETURN word,
                       rq.lang AS lang,
                       rq.source AS source,
                       coalesce(rq.search_count, 1) AS count,
                       rq.searched_at.epochMillis AS searched_at_ms
                ORDER BY searched_at_ms DESC
                LIMIT $limit
                """,
                limit=limit,
            )
            return await result.data()

    async def get_family(self, word: str, lang: str, source: str) -> FamilyResponse | None:
        """Legacy family reader (v1 tree cache). Served only when no v2 family exists."""
        async with self._driver.session(database=self._db) as session:
            result = await session.run(
                """
                MATCH (cg:ConceptGroup {primary_word: $word, primary_lang: $lang, source: $source})
                MATCH (cg)-[r:INCLUDES]->(q:Query)
                RETURN q.word AS word, q.lang AS lang, r.is_primary AS is_primary, cg.status AS status
                """,
                word=word, lang=lang, source=source,
            )
            records = await result.data()

        if not records:
            return None

        status: str = records[0]["status"]
        entries: list[FamilyEntry] = []
        for r in records:
            tree = await self.get(r["word"], r["lang"], source)
            if tree:
                entries.append(FamilyEntry(lang=r["lang"], is_primary=r["is_primary"], data=tree))

        return FamilyResponse(entries=entries, status=status)

    async def close(self) -> None:
        await self._driver.close()


def get_graph_cache(request: Any) -> GraphCache | None:
    return getattr(request.app.state, "graph_cache", None)
