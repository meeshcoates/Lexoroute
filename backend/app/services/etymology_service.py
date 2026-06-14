from app.models.etymology import EtymologyNode, EtymologyResponse
from app.services.sources.base import EtymologySource
from app.services import tree_builder


async def get_etymology(
    word: str,
    lang_code: str,
    source: EtymologySource,
) -> EtymologyResponse | None:
    result = await source.fetch_edges(word, lang_code)
    if not result.edges:
        return None

    root = tree_builder.build_tree(result.edges)
    if root is None:
        return None

    return EtymologyResponse(
        word=word,
        root=root,
        node_count=tree_builder.count_nodes(root),
    )
