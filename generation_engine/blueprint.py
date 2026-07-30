"""Reusable blueprint construction helpers."""

from __future__ import annotations

from hashlib import sha1

from .models import ComponentGraph, ComponentNode, GenerationBlueprint

REVISION_TOKEN_LENGTH = 8


def revision_token(revision_id: str) -> str:
    """Short, stable, name-safe token identifying one revision.

    Object names are capped at 63 characters, so the full revision id cannot
    be appended without risking truncation collisions between components.
    """
    return sha1(revision_id.encode("utf-8")).hexdigest()[:REVISION_TOKEN_LENGTH]


def deterministic_object_name(
    blueprint_id: str, component_id: str, token: str | None = None,
) -> str:
    prefix = "".join(part.title() for part in blueprint_id.split("-"))
    suffix = "".join(part.title() for part in component_id.split("_"))
    if not token:
        return f"{prefix}_{suffix}"[:63]
    # Reserve room for the token so distinct components never truncate to the
    # same scene name.
    budget = 63 - (len(token) + 1)
    return f"{f'{prefix}_{suffix}'[:budget]}_{token}"


def with_generated_names(
    blueprint: GenerationBlueprint, *, revision_id: str | None = None,
) -> GenerationBlueprint:
    """Assign scene object names, optionally scoped to one revision.

    Without ``revision_id`` names stay bare and deterministic. With it, every
    name carries a short revision token so the same subject can be generated
    repeatedly in one long-running Blender session without colliding.
    """
    token = revision_token(revision_id) if revision_id else None
    nodes = tuple(
        ComponentNode(
            node.component_id, node.component_type, node.parent_id,
            node.semantic_role, node.dimensions, node.location,
            node.rotation_degrees, node.attachment_point,
            node.symmetry_group, node.material_role,
            node.construction_strategy, node.dependencies,
            node.validation_rules,
            (
                deterministic_object_name(
                    blueprint.blueprint_id, node.component_id, token
                ),
            ),
        )
        for node in blueprint.component_graph.nodes
    )
    return GenerationBlueprint(
        blueprint.blueprint_id, blueprint.domain, blueprint.category,
        blueprint.style, blueprint.dimensions, blueprint.root_component,
        ComponentGraph(blueprint.component_graph.root_id, nodes),
        blueprint.constraints, blueprint.material_roles,
        blueprint.symmetry_policy, blueprint.detail_level,
        blueprint.camera_subjects, blueprint.validation_rules,
        blueprint.assumptions,
    )
