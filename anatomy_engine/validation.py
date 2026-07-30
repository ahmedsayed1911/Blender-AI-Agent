"""Deterministic anatomy-graph validation and hard complexity limits."""

from __future__ import annotations

from .models import AnatomyGraph, AnatomySpecification, AnatomyValidationResult

MAX_NODES = 60
MAX_APPENDAGES = 10
MAX_SEGMENTS_PER_CHAIN = 6
MAX_SURFACE_FEATURE_COUNT = 8


def validate_anatomy_graph(
    graph: AnatomyGraph, *, max_nodes: int = MAX_NODES,
) -> AnatomyValidationResult:
    errors: list[str] = []
    ids = [node.node_id for node in graph.nodes]
    if not graph.nodes or len(graph.nodes) > max_nodes:
        errors.append(f"anatomy node count must be between 1 and {max_nodes}")
    if len(ids) != len(set(ids)):
        errors.append("anatomy node IDs must be unique")
    known = set(ids)
    if graph.root_id not in known:
        errors.append("anatomy graph root is not a known node")
    roots = [node for node in graph.nodes if node.parent_id is None]
    if len(roots) != 1 or (roots and roots[0].node_id != graph.root_id):
        errors.append("anatomy graph requires exactly one declared root")
    for node in graph.nodes:
        if node.parent_id is not None and node.parent_id not in known:
            errors.append(f"{node.node_id} has an unknown parent {node.parent_id}")
    for edge in graph.edges:
        if edge.parent_id not in known or edge.child_id not in known:
            errors.append(f"edge {edge.edge_id} references an unknown node")
    parents = {node.node_id: node.parent_id for node in graph.nodes}
    for start in ids:
        seen: set[str] = set()
        current: str | None = start
        while current is not None:
            if current in seen:
                errors.append("anatomy graph contains a cycle")
                break
            seen.add(current)
            current = parents.get(current)
    for group in graph.symmetry_groups:
        if len(group.member_node_ids) < 2:
            errors.append(f"symmetry group {group.group_id} requires 2+ members")
        if any(member not in known for member in group.member_node_ids):
            errors.append(f"symmetry group {group.group_id} references unknown members")
    return AnatomyValidationResult(not errors, tuple(dict.fromkeys(errors)))


def validate_anatomy_specification(
    spec: AnatomySpecification, *,
    max_appendages: int = MAX_APPENDAGES,
    max_segments_per_chain: int = MAX_SEGMENTS_PER_CHAIN,
    max_surface_feature_count: int = MAX_SURFACE_FEATURE_COUNT,
) -> AnatomyValidationResult:
    result = validate_anatomy_graph(spec.graph)
    errors = list(result.errors)
    if len(spec.appendages) > max_appendages:
        errors.append(f"appendage count exceeds {max_appendages}")
    for chain in spec.chains:
        if not 1 <= chain.segment_count <= max_segments_per_chain:
            errors.append(f"chain {chain.chain_id} segment count is unsafe")
    for feature in spec.surface_features:
        if not 1 <= feature.count <= max_surface_feature_count:
            errors.append(f"surface feature {feature.feature_id} count is unsafe")
    known = {node.node_id for node in spec.graph.nodes}
    has_body = any(node.node_id == spec.graph.root_id for node in spec.graph.nodes)
    if not has_body:
        errors.append("anatomy specification is missing a root body core")
    if "head" not in known:
        errors.append("anatomy specification is missing a head")
    return AnatomyValidationResult(not errors, tuple(dict.fromkeys(errors)))
