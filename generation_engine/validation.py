"""Blueprint, attachment, proportion, symmetry, and grounding validation."""

from __future__ import annotations

from math import dist

from .component_graph import validate_component_graph
from .domains import SUPPORTED_CATEGORIES, SUPPORTED_SYMMETRY
from .models import GenerationBlueprint, GenerationValidationResult


def validate_blueprint(
    blueprint: GenerationBlueprint, *, max_nodes: int = 64,
    max_objects: int = 80, connectivity_tolerance: float = .35,
    ground_tolerance: float = .08,
) -> GenerationValidationResult:
    errors: list[str] = []
    graph_result = validate_component_graph(
        blueprint.component_graph, max_nodes=max_nodes, max_objects=max_objects
    )
    errors.extend(graph_result.violations)
    if blueprint.category not in SUPPORTED_CATEGORIES[blueprint.domain]:
        errors.append("blueprint category is unsupported for its domain")
    if blueprint.symmetry_policy not in SUPPORTED_SYMMETRY:
        errors.append("blueprint symmetry policy is unsupported")
    by_id = {node.component_id: node for node in blueprint.component_graph.nodes}
    for node in blueprint.component_graph.nodes:
        if node.parent_id is not None and node.attachment_point is not None:
            parent = by_id[node.parent_id]
            maximum = max(parent.dimensions) + max(node.dimensions)
            if dist(node.location, node.attachment_point) > (
                maximum + connectivity_tolerance
            ):
                errors.append(
                    f"{node.component_id} is disconnected from "
                    f"{node.parent_id}"
                )
        if "grounded" in node.validation_rules:
            bottom = node.location[2] - node.dimensions[2] / 2
            if abs(bottom) > ground_tolerance:
                errors.append(f"{node.component_id} does not contact ground")
    if blueprint.domain.value == "hard_surface_product":
        base = by_id.get("base")
        shade = by_id.get("shade")
        if base and base.dimensions[0] < .18:
            errors.append("lamp base is not plausibly stable")
        if shade and shade.location[2] <= base.location[2]:
            errors.append("lamp shade must be above its base")
    if blueprint.domain.value == "stylized_creature":
        for constraint in blueprint.constraints:
            missing = set(constraint.component_ids) - set(by_id)
            if missing:
                errors.append(
                    f"constraint {constraint.rule} references missing "
                    "components: " + ", ".join(sorted(missing))
                )
        groups: dict[str, list] = {}
        for node in blueprint.component_graph.nodes:
            if node.symmetry_group:
                groups.setdefault(node.symmetry_group, []).append(node)
        for group_id, members in groups.items():
            if len(members) != 2:
                continue
            a, b = members
            if any(
                abs(x-y) > max(x, y)*.15
                for x, y in zip(a.dimensions, b.dimensions)
            ):
                errors.append(f"symmetry group {group_id} violates bilateral proportions")
    return GenerationValidationResult(not errors, tuple(dict.fromkeys(errors)))
