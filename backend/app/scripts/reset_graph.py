"""Destructive dev reset for the Neo4j graph cache (Phase 3).

Wipes ALL data, drops EVERY constraint, and recreates only the current
(Phase-2/3) schema. This is the fresh-setup path for an experimental database
where old contents are disposable — it deliberately does NOT preserve anything,
unlike `migrate_constraints` (which carefully kept Phase-1 data and is now
superseded for fresh setups).

    uv run python -m app.scripts.reset_graph          # dry run — prints the plan
    uv run python -m app.scripts.reset_graph --yes    # actually wipe + recreate

The constraint DDL is imported from graph_cache (GRAPH_CONSTRAINTS) so the reset
can never recreate a schema that drifts from what the app creates at startup.
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from neo4j import AsyncGraphDatabase

from app.config import settings
from app.services.graph_cache import GRAPH_CONSTRAINTS


async def _reset(*, confirmed: bool) -> int:
    if not settings.neo4j_uri or not settings.neo4j_password:
        print("ERROR: NEO4J_URI and NEO4J_PASSWORD must be set in .env", file=sys.stderr)
        return 1

    target = f"{settings.neo4j_uri} (database={settings.neo4j_database})"
    constraint_names = ", ".join(name for name, _ in GRAPH_CONSTRAINTS)

    if not confirmed:
        print("DRY RUN — this would DESTRUCTIVELY reset:")
        print(f"  target: {target}")
        print("  1. DETACH DELETE every node and relationship")
        print("  2. DROP every existing constraint")
        print(f"  3. CREATE the {len(GRAPH_CONSTRAINTS)} current constraints: {constraint_names}")
        print("\nNothing was changed. Re-run with --yes to execute.")
        return 0

    print(f"Resetting {target} …")
    driver = AsyncGraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_username, settings.neo4j_password),
    )
    db = settings.neo4j_database
    try:
        # 1. Delete all data in batched transactions so a large store can't OOM.
        #    Scoped `CALL (n) { ... }` form (the `CALL { WITH n ... }` variant is
        #    deprecated on recent Neo4j / Aura).
        async with driver.session(database=db) as session:
            result = await session.run(
                "MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 10000 ROWS"
            )
            await result.consume()
        print("  deleted all nodes and relationships")

        # 2. Drop EVERY existing constraint (clears Phase-1 / stray names too).
        async with driver.session(database=db) as session:
            result = await session.run("SHOW CONSTRAINTS YIELD name RETURN name")
            names = [r["name"] async for r in result]
        for name in names:
            async with driver.session(database=db) as session:
                await session.run(f"DROP CONSTRAINT {name} IF EXISTS")
            print(f"  dropped constraint: {name}")
        if not names:
            print("  (no existing constraints)")

        # 3. Recreate only the current schema.
        for name, cypher in GRAPH_CONSTRAINTS:
            async with driver.session(database=db) as session:
                await session.run(cypher)
            print(f"  created constraint: {name}")

        print("Reset complete — fresh Phase-2/3 schema, no data.")
        return 0
    finally:
        await driver.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Destructively reset the Neo4j graph cache to a fresh Phase-2/3 schema."
    )
    ap.add_argument(
        "--yes",
        action="store_true",
        help="Actually perform the destructive reset. Without it, this is a dry run.",
    )
    args = ap.parse_args(argv)
    return asyncio.run(_reset(confirmed=args.yes))


if __name__ == "__main__":
    sys.exit(main())
