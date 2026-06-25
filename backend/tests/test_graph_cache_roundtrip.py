"""Live store_graph → get_graph round-trip persistence regression guard.

SKIPPED unless a real Neo4j is configured and not bypassed — matching the repo's
choice to omit live tests where no database is reachable (e.g. CI). It runs
locally, where the dev DB is up.

Why it exists: finding #1's bug — get_graph read a relationship via
`result.data()`, which materializes a rel as a tuple and DROPS its properties —
sat dormant behind 100 green unit tests because there was ZERO live coverage of
the store→read path. This test exercises the real Cypher glue (the
`properties(sn)` read) and every graph metadata field, so a regression is caught.

The fixture data is synthetic and clearly namespaced (`__rt_selftest__`) so it
can never collide with a real cached word, and it is purged in a finally block.
"""
from __future__ import annotations

import pytest

from app.config import settings
from app.models.etymology import (
    DerivationComponent,
    DerivationEvent,
    GraphEdge,
    GraphNode,
    GraphResponse,
)

pytestmark = pytest.mark.skipif(
    not (settings.neo4j_uri and settings.neo4j_password) or settings.bypass_legacy_cache,
    reason="needs a live Neo4j (NEO4J_URI/PASSWORD set, bypass_legacy_cache off)",
)

_WORD, _LANG, _SOURCE = "__rt_selftest__", "zz", "__rt_selftest__"
_NODE_IDS = ["rt-head", "rt-root"]


def _sample_graph() -> GraphResponse:
    head = GraphNode(
        id="rt-head", lemma="qux", language="Testish", language_qid=None,
        lang_code="zz", coordinates=(1.0, 2.0), era=-100, source="rt",
        ipa="/kwʌks/", transliteration="qux-tr", gloss="a test gloss", confidence=1.0,
    )
    root = GraphNode(
        id="rt-root", lemma="*quxⁿ", language="Proto-Testish", language_qid=None,
        lang_code="zz-pro", coordinates=None, era=-2000, source="rt", confidence=0.7,
    )
    edge = GraphEdge(
        source_id="rt-head", target_id="rt-root", relation="inherited",
        citation="rt-cite", source="rt", confidence=0.7,
    )
    event = DerivationEvent(
        result_id="rt-head",
        components=[DerivationComponent(node_id="rt-root", role="stem", order=0)],
        relation="compound", source="rt", confidence=0.9,
    )
    return GraphResponse(
        word=_WORD, nodes=[head, root], edges=[edge],
        root_ids=["rt-root"], node_count=2, events=[event],
    )


async def _purge(cache) -> None:
    """Remove the synthetic Query, its snapshot rels, and the synthetic EtymNodes."""
    async with cache._driver.session(database=cache._db) as s:
        r = await s.run(
            "MATCH (q:Query {word:$w, lang:$l, source:$s, mode:'etymology'}) "
            "RETURN q.query_id AS qid", w=_WORD, l=_LANG, s=_SOURCE,
        )
        rec = await r.single()
        qid = rec["qid"] if rec else None
    if qid:
        async with cache._driver.session(database=cache._db) as s:
            await s.run("MATCH ()-[se:SNAP_EDGE {query_id:$qid}]->() DELETE se", qid=qid)
    async with cache._driver.session(database=cache._db) as s:
        await s.run(
            "MATCH (q:Query {word:$w, lang:$l, source:$s, mode:'etymology'}) DETACH DELETE q",
            w=_WORD, l=_LANG, s=_SOURCE,
        )
    async with cache._driver.session(database=cache._db) as s:
        await s.run("MATCH (n:EtymNode) WHERE n.id IN $ids DETACH DELETE n", ids=_NODE_IDS)


@pytest.mark.asyncio
async def test_store_get_roundtrip_preserves_graph_metadata_fields():
    from app.services.graph_cache import GraphCache

    cache = GraphCache(
        settings.neo4j_uri, settings.neo4j_username,
        settings.neo4j_password, settings.neo4j_database,
    )
    graph = _sample_graph()
    try:
        await cache.store_graph(_WORD, _LANG, _SOURCE, graph)
        got = await cache.get_graph(_WORD, _LANG, _SOURCE)
        assert got is not None, "cache miss after store — get_graph read failed"

        head = next(n for n in got.nodes if n.id == "rt-head")
        assert head.ipa == "/kwʌks/"
        assert head.transliteration == "qux-tr"
        assert head.gloss == "a test gloss"
        assert head.coordinates == (1.0, 2.0)

        root = next(n for n in got.nodes if n.id == "rt-root")
        assert root.confidence == 0.7
        assert root.coordinates is None
        assert set(got.root_ids) == {"rt-root"}

        assert len(got.edges) == 1
        assert got.edges[0].source == "rt"
        assert got.edges[0].confidence == 0.7
        assert got.edges[0].citation == "rt-cite"

        assert len(got.events) == 1
        assert got.events[0].relation == "compound"
        assert {c.node_id for c in got.events[0].components} == {"rt-root"}
    finally:
        await _purge(cache)
        await cache.close()
