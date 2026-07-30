"""Bridge general semantic objects into the existing generation pipeline.

Produces a standard ``GenerationBlueprint`` so geometry_engine, ownership,
GLB export, animation, and the web workflow are all reused unchanged.
"""

from __future__ import annotations

from generation_engine.blueprint import with_generated_names
from generation_engine.models import (
    ComponentGraph, GenerationBlueprint, GenerationConstraint, GenerationDomain,
)

from .camera import select_camera_framing
from .layout import compile_to_component_nodes, measure_bounds, place_components
from .models import ObjectFamily, ObjectSpecification

# General objects are staged away from preserved factory-origin content, the
# same convention the existing generators use.
STAGE_OFFSET_X = 20.0

_ANIMATION_PRESETS = {
    ObjectFamily.CREATURE: ("creature_idle", "turntable_360", "camera_orbit"),
    ObjectFamily.PRODUCT: ("product_reveal", "turntable_360", "camera_orbit"),
    ObjectFamily.BLADED_TOOL: ("turntable_360", "camera_orbit"),
    ObjectFamily.MECHANICAL_FIGURE: ("turntable_360", "camera_orbit"),
    ObjectFamily.VEHICLE: ("turntable_360", "camera_orbit"),
    ObjectFamily.ARCHITECTURE: ("camera_orbit", "turntable_360"),
    ObjectFamily.CONTAINER: ("turntable_360", "camera_orbit"),
}


def supported_animation_presets(family: ObjectFamily) -> tuple[str, ...]:
    """Presets safe for a family. Turntable and orbit always apply."""
    return _ANIMATION_PRESETS.get(family, ("turntable_360", "camera_orbit"))


def blueprint_from_specification(
    specification: ObjectSpecification, *, style: str = "general",
    detail_level: str = "medium", revision_id: str | None = None,
    stage_offset_x: float = STAGE_OFFSET_X,
) -> GenerationBlueprint:
    """Convert a validated semantic object into a GenerationBlueprint."""
    nodes = compile_to_component_nodes(
        specification, stage_offset_x=stage_offset_x
    )
    placements, _ = place_components(specification)
    bounds = measure_bounds(placements)

    grounded = tuple(
        node.component_id for node in nodes
        if "grounded" in node.validation_rules
    )
    symmetric = tuple(
        node.component_id for node in nodes if node.symmetry_group
    )
    root_id = specification.root_id
    constraints = [GenerationConstraint(
        "structural_hierarchy", tuple(node.component_id for node in nodes),
    )]
    if grounded:
        constraints.append(GenerationConstraint("grounded_contact", grounded))
    if symmetric:
        constraints.append(GenerationConstraint("symmetry_pairs", symmetric))

    material_roles = tuple(dict.fromkeys(node.material_role for node in nodes))
    blueprint = GenerationBlueprint(
        blueprint_id=specification.object_id,
        domain=GenerationDomain.GENERAL_OBJECT,
        category=specification.family.value,
        style=style,
        dimensions=bounds,
        root_component=root_id,
        component_graph=ComponentGraph(root_id, nodes),
        constraints=tuple(constraints),
        material_roles=material_roles,
        symmetry_policy=(
            "bilateral_x" if specification.symmetry_groups else "none"
        ),
        detail_level=detail_level,
        camera_subjects=tuple(node.component_id for node in nodes),
        validation_rules=(
            "structural_composition", "subject_fully_framed",
            "grounded_contact" if grounded else "free_standing",
        ),
        assumptions=specification.assumptions,
    )
    return with_generated_names(blueprint, revision_id=revision_id)


def camera_for_specification(specification: ObjectSpecification):
    placements, _ = place_components(specification)
    return select_camera_framing(
        specification.family, measure_bounds(placements)
    )
