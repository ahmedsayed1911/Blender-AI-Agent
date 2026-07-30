"""Strict semantic component-graph validation."""

from __future__ import annotations

import re

from .domains import SUPPORTED_STRATEGIES
from .models import ComponentGraph, GenerationValidationResult

_ID = re.compile(r"^[a-z][a-z0-9_]{0,62}$")


def validate_component_graph(
    graph: ComponentGraph, *, max_nodes: int = 64, max_objects: int = 80,
) -> GenerationValidationResult:
    errors: list[str] = []
    if not graph.nodes or len(graph.nodes) > max_nodes:
        errors.append(f"component count must be between 1 and {max_nodes}")
    ids = [node.component_id for node in graph.nodes]
    if len(ids) != len(set(ids)):
        errors.append("component IDs must be unique")
    if any(not _ID.fullmatch(value) for value in ids):
        errors.append("component IDs must use deterministic snake_case names")
    roots = [node for node in graph.nodes if node.parent_id is None]
    if len(roots) != 1 or not roots or roots[0].component_id != graph.root_id:
        errors.append("component graph requires exactly one declared root")
    known = set(ids)
    for node in graph.nodes:
        if node.parent_id is not None and node.parent_id not in known:
            errors.append(f"{node.component_id} has unknown parent {node.parent_id}")
        if node.construction_strategy not in SUPPORTED_STRATEGIES:
            errors.append(
                f"{node.component_id} uses unsupported strategy "
                f"{node.construction_strategy}"
            )
        if any(dependency not in known for dependency in node.dependencies):
            errors.append(f"{node.component_id} has an unknown dependency")
    parents = {node.component_id: node.parent_id for node in graph.nodes}
    for start in ids:
        seen: set[str] = set()
        current: str | None = start
        while current is not None:
            if current in seen:
                errors.append("component graph contains a cycle")
                break
            seen.add(current)
            current = parents.get(current)
    generated = [
        name for node in graph.nodes for name in node.generated_object_names
    ]
    if len(generated) > max_objects:
        errors.append(f"generated object count exceeds {max_objects}")
    if len(generated) != len(set(generated)):
        errors.append("generated object names must be unique")
    return GenerationValidationResult(not errors, tuple(dict.fromkeys(errors)))
