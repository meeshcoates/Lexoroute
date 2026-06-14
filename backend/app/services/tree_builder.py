from app.models.etymology import RawEtymologyEdge, EtymologyNode
from app.data.language_coords import LANGUAGE_COORDS
from app.data.language_registry import LANGUAGE_REGISTRY


def build_tree(edges: list[RawEtymologyEdge]) -> EtymologyNode | None:
    if not edges:
        return None

    nodes: dict[str, EtymologyNode] = {}
    for edge in edges:
        # Resolve display name + coords, preferring the code-keyed registry, then
        # the legacy QID-keyed coords. Unknown-code nodes (lang_qid=None) keep a
        # string stand-in so the legacy EtymologyNode (non-null language/qid) is
        # still valid — the v1 tree path never crashes on a kept unknown node.
        registry_entry = LANGUAGE_REGISTRY.get(edge.lang_code) if edge.lang_code else None
        coords_info = LANGUAGE_COORDS.get(edge.lang_qid) if edge.lang_qid else None
        if registry_entry:
            language = registry_entry.name
            coordinates = (registry_entry.lat, registry_entry.lng) if registry_entry.lat is not None else None
            era = registry_entry.era
        elif coords_info:
            language = coords_info.name
            coordinates = (coords_info.lat, coords_info.lng)
            era = coords_info.era
        else:
            language = edge.lang_code or edge.lang_qid or "Unknown"
            coordinates = None
            era = None
        nodes[edge.node_id] = EtymologyNode(
            id=edge.node_id,
            lemma=edge.lemma,
            language=language,
            language_qid=edge.lang_qid or edge.lang_code or "und",
            coordinates=coordinates,
            era=era,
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
