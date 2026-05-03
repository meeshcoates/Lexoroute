from app.models.etymology import RawEtymologyEdge, EtymologyNode
from app.data.language_coords import LANGUAGE_COORDS


def build_tree(edges: list[RawEtymologyEdge]) -> EtymologyNode | None:
    if not edges:
        return None

    nodes: dict[str, EtymologyNode] = {}
    for edge in edges:
        info = LANGUAGE_COORDS.get(edge.lang_qid)
        nodes[edge.node_id] = EtymologyNode(
            id=edge.node_id,
            lemma=edge.lemma,
            language=info.name if info else edge.lang_qid,
            language_qid=edge.lang_qid,
            coordinates=(info.lat, info.lng) if info else None,
            era=info.era if info else None,
            source=edge.source,
            children=[],
        )

    # Build parent → children mapping
    children_map: dict[str, list[str]] = {nid: [] for nid in nodes}
    roots: list[str] = []

    for edge in edges:
        if edge.parent_id and edge.parent_id in nodes:
            children_map[edge.parent_id].append(edge.node_id)
        elif edge.parent_id is None:
            roots.append(edge.node_id)

    def sort_key(node_id: str) -> tuple[float, str]:
        era = nodes[node_id].era
        return (era if era is not None else float("inf"), nodes[node_id].lemma.casefold())

    def attach_children(node_id: str) -> EtymologyNode:
        node = nodes[node_id]
        child_ids = sorted(children_map.get(node_id, []), key=sort_key)
        node.children = [attach_children(cid) for cid in child_ids]
        return node

    if not roots:
        # Fallback: pick node with no parent found in our set
        child_ids = {e.node_id for e in edges if e.parent_id is not None}
        all_ids = set(nodes.keys())
        candidates = all_ids - child_ids
        roots = sorted(candidates, key=sort_key) if candidates else [next(iter(nodes))]
    else:
        roots = sorted(roots, key=sort_key)

    root = attach_children(roots[0])
    return root


def count_nodes(node: EtymologyNode) -> int:
    return 1 + sum(count_nodes(c) for c in node.children)
