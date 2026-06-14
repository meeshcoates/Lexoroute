from __future__ import annotations

import logging
import time
from typing import Any

from neo4j import AsyncGraphDatabase, AsyncDriver

from app.models.etymology import EtymologyNode, EtymologyResponse, FamilyEntry, FamilyResponse

log = logging.getLogger(__name__)

# Bumped whenever expansion logic changes meaningfully, forcing a one-time
# re-expansion of every existing ConceptGroup.
#   v2 = atlas mode (all languages, no shared-ancestry filter, Wikidata labels)
#   v3 = concept disambiguation fix (avoid proper-noun decoys e.g. 'meat'→Meath)
#   v4 = search-ranked exact aliases + Wiktionary translation subpages/variants
EXPAND_VERSION = 4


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

    async def init_constraints(self) -> None:
        async with self._driver.session(database=self._db) as session:
            await session.run(
                "CREATE CONSTRAINT etym_node_key IF NOT EXISTS "
                "FOR (n:EtymNode) REQUIRE n.key IS UNIQUE"
            )
            await session.run(
                "CREATE CONSTRAINT query_unique IF NOT EXISTS "
                "FOR (q:Query) REQUIRE (q.word, q.lang, q.source) IS NODE KEY"
            )
            await session.run(
                "CREATE CONSTRAINT concept_group_key IF NOT EXISTS "
                "FOR (cg:ConceptGroup) REQUIRE (cg.primary_word, cg.primary_lang, cg.source) IS NODE KEY"
            )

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
            # Using explicit key lookup avoids Neo4j's no-repeated-relationships rule
            # that fires when mixing variable-length and fixed-length paths on the same rel type.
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

        # The global EtymNode graph can contain cycles (contradictory chains
        # merged by lemma+qid across many words) and diamonds. Build each node at
        # most once so the reader terminates and stays linear.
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
            # Upsert all nodes (first writer wins — don't overwrite richer data)
            await tx.run(
                "UNWIND $nodes AS p MERGE (n:EtymNode {key: p.key}) ON CREATE SET n = p",
                nodes=nodes,
            )
            # Upsert edges — within the same transaction so MATCH sees the nodes above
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
            # Create / update the Query node and link to root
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

    async def should_expand(self, word: str, lang: str, source: str) -> bool:
        """Return True if expansion should run.

        Re-expands when: never expanded; the stored expansion predates the current
        EXPAND_VERSION (logic changed); or a previous run found zero entries and is
        older than 24 h (guards against stale empty results from since-fixed bugs).
        """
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
            return True  # Never expanded

        if record["status"] == "expanding":
            return False  # Currently in progress

        if record["version"] != EXPAND_VERSION:
            return True  # Expanded under older logic — refresh

        # If it finished with no results, allow one retry after 24 h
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
                // Clear stale secondary entries so a re-expansion replaces them
                // cleanly (e.g. wrong-concept results from a since-fixed bug).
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

    async def shares_ancestry(
        self, word1: str, lang1: str, word2: str, lang2: str, source: str
    ) -> bool:
        """Return True if the two query trees share at least one EtymNode (i.e. are genuine cognates)."""
        async with self._driver.session(database=self._db) as session:
            result = await session.run(
                """
                MATCH (q1:Query {word: $word1, lang: $lang1, source: $source})-[:HAS_ROOT]->(r1)
                MATCH (q2:Query {word: $word2, lang: $lang2, source: $source})-[:HAS_ROOT]->(r2)
                MATCH (r1)<-[:DERIVED_FROM*0..20]-(n1)
                MATCH (r2)<-[:DERIVED_FROM*0..20]-(n2)
                WHERE n1.key = n2.key
                RETURN true AS shared
                LIMIT 1
                """,
                word1=word1, lang1=lang1, word2=word2, lang2=lang2, source=source,
            )
            record = await result.single()
            return record is not None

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
        """Mark a Query as user-initiated and bump its recency + count.

        Only the router calls this (the word a person actually typed), so the
        many secondary Query nodes created during expansion never get a
        searched_at and stay out of the 'recently explored' feed.
        """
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

    async def get_recent(self, limit: int = 12) -> list[dict]:
        """Most recently searched distinct words (newest first), excluding LLM
        lookups — re-running those would silently incur AI cost on click."""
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
