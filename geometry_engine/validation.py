"""Deterministic geometry specification validation and complexity limits."""

from __future__ import annotations

import math

from .models import (
    GeometryPlan, GeometrySpecification, GeometryValidationResult, SkeletonGraph,
)


def _finite3(value) -> bool:
    return len(value) == 3 and all(
        not isinstance(item, bool) and isinstance(item, (int, float))
        and math.isfinite(item) for item in value
    )


def validate_skeleton(
    graph: SkeletonGraph, *, max_nodes: int = 128, max_edges: int = 192
) -> GeometryValidationResult:
    errors: list[str] = []
    ids = [node.node_id for node in graph.nodes]
    if not graph.nodes or len(graph.nodes) > max_nodes:
        errors.append("skeleton node count is outside safe limits")
    if len(graph.edges) > max_edges:
        errors.append("skeleton edge count exceeds safe limit")
    if len(ids) != len(set(ids)):
        errors.append("skeleton node IDs must be unique")
    known = set(ids)
    for node in graph.nodes:
        if not _finite3(node.position) or not _finite3(node.orientation):
            errors.append(f"node {node.node_id} has non-finite vectors")
        if not math.isfinite(node.radius) or node.radius <= 0:
            errors.append(f"node {node.node_id} radius must be positive")
        if node.parent_id is not None and node.parent_id not in known:
            errors.append(f"node {node.node_id} has unknown parent")
    edge_ids: set[str] = set()
    adjacency: dict[str, list[str]] = {item: [] for item in known}
    for edge in graph.edges:
        if edge.edge_id in edge_ids:
            errors.append("skeleton edge IDs must be unique")
        edge_ids.add(edge.edge_id)
        if edge.start_node_id not in known or edge.end_node_id not in known:
            errors.append(f"edge {edge.edge_id} has unknown node reference")
            continue
        adjacency[edge.start_node_id].append(edge.end_node_id)
        if edge.start_radius <= 0 or edge.end_radius <= 0:
            errors.append(f"edge {edge.edge_id} radii must be positive")
        if not 1 <= edge.segment_count <= 32:
            errors.append(f"edge {edge.edge_id} segment count is unsafe")
    if not graph.root_ids or any(root not in known for root in graph.root_ids):
        errors.append("skeleton must have valid roots")
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node_id: str):
        if node_id in visiting:
            errors.append("skeleton cycles are unsupported")
            return
        if node_id in visited:
            return
        visiting.add(node_id)
        for child in adjacency[node_id]:
            visit(child)
        visiting.remove(node_id)
        visited.add(node_id)

    for node_id in known:
        visit(node_id)
    return GeometryValidationResult(not errors, tuple(dict.fromkeys(errors)))


def validate_specification(spec: GeometrySpecification) -> GeometryValidationResult:
    result = validate_skeleton(spec.skeleton)
    errors = list(result.errors)
    profile_ids = [profile.profile_id for profile in spec.profiles]
    if len(profile_ids) != len(set(profile_ids)):
        errors.append("profile IDs must be unique")
    known_profiles = set(profile_ids)
    for profile in spec.profiles:
        if any(not math.isfinite(value) or value <= 0 for value in profile.dimensions):
            errors.append(f"profile {profile.profile_id} dimensions must be positive")
    for surface in spec.surfaces:
        if surface.profile_id not in known_profiles:
            errors.append(f"surface {surface.segment_id} references unknown profile")
    return GeometryValidationResult(not errors, tuple(errors))


def validate_geometry_plan(
    plan: GeometryPlan, *, max_operations: int = 160,
    max_vertices_per_object: int = 50_000, max_faces_per_object: int = 50_000,
    max_total_vertices: int = 250_000, max_total_faces: int = 250_000,
) -> GeometryValidationResult:
    errors = []
    if len(plan.operations) > max_operations:
        errors.append("geometry operation count exceeds configured limit")
    if plan.estimated_vertices > max_total_vertices:
        errors.append("estimated total vertices exceed configured limit")
    if plan.estimated_faces > max_total_faces:
        errors.append("estimated total faces exceed configured limit")
    for operation in plan.operations:
        vertices = int(operation.arguments.get("_estimated_vertices", 0))
        faces = int(operation.arguments.get("_estimated_faces", 0))
        if vertices > max_vertices_per_object or faces > max_faces_per_object:
            errors.append(f"{operation.operation_id} exceeds per-object complexity")
    return GeometryValidationResult(not errors, tuple(errors))
