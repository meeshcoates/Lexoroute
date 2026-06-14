"""One-off Phase-2 constraint migration.

Drops the Phase-1 Neo4j constraints and creates Phase-2 replacements.
Run ONCE against a live database before deploying Phase-2 backend code:

    uv run python -m app.scripts.migrate_constraints

Phase-1 constraints removed:
  etym_node_key     — UNIQUE on EtymNode.key  (lemma::qid)
  query_unique      — NODE KEY on (Query.word, .lang, .source)
  concept_group_key — NODE KEY on (ConceptGroup.primary_word, .primary_lang, .source)

Phase-2 constraints created:
  etym_node_id       — UNIQUE on EtymNode.id  (blake2b canonical hash)
  query_unique_v2    — NODE KEY on (Query.word, .lang, .source, .mode)
  concept_group_key_v2 — NODE KEY on (ConceptGroup.primary_word, .primary_lang, .source, .mode)

Safety notes:
  - Dropping etym_node_key / query_unique does NOT delete node data.
  - NODE KEY constraints require the keyed properties to EXIST on every matching
    node. Phase-1 Query/ConceptGroup nodes have no `mode`, so this script first
    backfills `mode = 'etymology'` on them; without that, constraint creation
    fails. After the backfill those nodes ARE keyed like Phase-2 nodes, but they
    stay isolated from v2 reads by the `schema_version` guard (legacy Query nodes
    have no schema_version, so get_graph / get_family_v2 filter them out).
  - Existing EtymNode nodes keyed by `.key` also carry an old-format `.id`
    (e.g. `wikidata:Q1860:salt`), distinct from the Phase-2 blake2b ids, so they
    will not collide with v2 nodes under the `etym_node_id` UNIQUE constraint.
    They are garbage-collected in Phase 5.
  - With bypass_legacy_cache=True in .env, init_constraints tolerates stale
    constraints during development. Remove that flag once this script has run.
  - The script is idempotent: re-running against a migrated DB is a no-op
    (old constraints already gone, new ones already present, mode already set).
"""
from __future__ import annotations

import asyncio
import sys

from neo4j import AsyncGraphDatabase

from app.config import settings

_OLD_CONSTRAINTS = ["etym_node_key", "query_unique", "concept_group_key"]

_NEW_CONSTRAINTS: list[tuple[str, str]] = [
    (
        "etym_node_id",
        "CREATE CONSTRAINT etym_node_id IF NOT EXISTS "
        "FOR (n:EtymNode) REQUIRE n.id IS UNIQUE",
    ),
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


async def _migrate() -> None:
    if not settings.neo4j_uri or not settings.neo4j_password:
        print("ERROR: NEO4J_URI and NEO4J_PASSWORD must be set in .env", file=sys.stderr)
        sys.exit(1)

    driver = AsyncGraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_username, settings.neo4j_password),
    )
    db = settings.neo4j_database

    try:
        async with driver.session(database=db) as session:
            result = await session.run(
                "SHOW CONSTRAINTS YIELD name RETURN name"
            )
            existing = {r["name"] async for r in result}

        # Drop stale Phase-1 constraints.
        for name in _OLD_CONSTRAINTS:
            if name in existing:
                async with driver.session(database=db) as session:
                    await session.run(f"DROP CONSTRAINT {name} IF EXISTS")
                print(f"  dropped: {name}")
            else:
                print(f"  already absent: {name}")

        # Backfill mode='etymology' on Phase-1 nodes that lack it.
        # query_unique_v2 and concept_group_key_v2 are NODE KEY constraints —
        # Neo4j requires all keyed properties to be present on every matching node.
        # Without this backfill, creating those constraints fails if Phase-1 nodes exist.
        async with driver.session(database=db) as session:
            r = await session.run(
                "MATCH (q:Query) WHERE q.mode IS NULL "
                "SET q.mode = 'etymology' RETURN count(q) AS n"
            )
            rec = await r.single()
            print(f"  backfilled Query.mode on {rec['n']} existing nodes")

        async with driver.session(database=db) as session:
            r = await session.run(
                "MATCH (cg:ConceptGroup) WHERE cg.mode IS NULL "
                "SET cg.mode = 'etymology' RETURN count(cg) AS n"
            )
            rec = await r.single()
            print(f"  backfilled ConceptGroup.mode on {rec['n']} existing nodes")

        # Pre-flight: a NODE KEY cannot be created if any keyed tuple is duplicated.
        # The backfill above keeps legacy nodes unique (old constraints guaranteed
        # uniqueness on the no-mode prefix), so duplicates only arise if Phase-2 code
        # wrote mode-bearing nodes BEFORE this migration ran (against the documented
        # order). Abort with a clear message instead of a cryptic constraint error.
        async with driver.session(database=db) as session:
            r = await session.run(
                """
                MATCH (q:Query)
                WITH q.word AS w, q.lang AS l, q.source AS s, q.mode AS m, count(*) AS c
                WHERE c > 1
                RETURN count(*) AS dupes
                """
            )
            q_dupes = (await r.single())["dupes"]
        async with driver.session(database=db) as session:
            r = await session.run(
                """
                MATCH (cg:ConceptGroup)
                WITH cg.primary_word AS w, cg.primary_lang AS l,
                     cg.source AS s, cg.mode AS m, count(*) AS c
                WHERE c > 1
                RETURN count(*) AS dupes
                """
            )
            cg_dupes = (await r.single())["dupes"]

        if q_dupes or cg_dupes:
            print(
                f"ERROR: duplicate node-key tuples found "
                f"(Query={q_dupes}, ConceptGroup={cg_dupes}). "
                "This indicates Phase-2 code wrote mode-bearing nodes before this "
                "migration ran. Resolve the duplicates manually, then re-run.",
                file=sys.stderr,
            )
            sys.exit(1)

        # Create Phase-2 constraints.
        for name, cypher in _NEW_CONSTRAINTS:
            async with driver.session(database=db) as session:
                await session.run(cypher)
            if name in existing:
                print(f"  already present: {name}")
            else:
                print(f"  created: {name}")

        print("Migration complete.")
    finally:
        await driver.close()


if __name__ == "__main__":
    asyncio.run(_migrate())
