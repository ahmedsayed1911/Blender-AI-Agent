"""Assemble a complete refined design plan.

Reuses the existing compiler for collections, materials, lighting, camera,
isolation, and rendering, and swaps the geometry body for refined forms.
"""

from __future__ import annotations

from dataclasses import dataclass

from core.design_models import DesignPlan, DesignStep
from general_3d_engine.adapter import STAGE_OFFSET_X, blueprint_from_specification
from general_3d_engine.layout import compile_to_component_nodes
from general_3d_engine.models import ObjectSpecification
from generation_engine.blueprint import revision_token as _revision_token
from generation_engine.compiler import _material_parameters, _revision_suffix

from .articulation import (
    ArticulationReadiness, ArticulationSpecification, build_articulation,
    evaluate_articulation,
)
from .budget import budget_policy, resolve_budget
from .compiler import compile_refinement_plan
from .models import RefinementSpecification
from .refiner import ATTACHMENT_LENGTH, WORLD_EXTENT, refine_components
from .silhouette import analyze_silhouette, repair_silhouette


@dataclass(frozen=True, slots=True)
class RefinedBuild:
    blueprint: object
    refinement: RefinementSpecification
    plan: DesignPlan
    geometry_plan: object
    object_names: tuple[str, ...]
    silhouette_before: object
    silhouette_repairs: tuple[str, ...]
    # The placed components this build actually used, after staging and any
    # silhouette repair. Anything that reasons about where the geometry *is*
    # -- motion above all -- must use these rather than re-deriving them, or
    # it will work from unstaged positions and pivot the subject apart.
    nodes: tuple = ()
    # Which semantic regions may later be driven, and whether the subject is
    # structurally ready for that. Descriptive only: no rig, no keyframes.
    articulation: ArticulationSpecification | None = None
    articulation_readiness: ArticulationReadiness | None = None


def build_refined_plan(
    specification: ObjectSpecification, *, job_id: str, revision_id: str,
    budget: str = "high", render_preview: bool = True,
    asymmetry_seed: int | None = 7, repair_silhouette_issues: bool = True,
    max_steps: int = 760, camera_preset: str | None = None,
) -> RefinedBuild:
    """Refine a semantic object and compile a complete owned design plan."""
    nodes = compile_to_component_nodes(
        specification, stage_offset_x=STAGE_OFFSET_X
    )
    blueprint = blueprint_from_specification(
        specification, revision_id=revision_id,
    )
    return build_refined_plan_for_nodes(
        nodes, blueprint=blueprint, family=specification.family,
        object_id=specification.object_id, job_id=job_id,
        revision_id=revision_id, budget=budget,
        render_preview=render_preview, asymmetry_seed=asymmetry_seed,
        repair_silhouette_issues=repair_silhouette_issues,
        max_steps=max_steps, camera_preset=camera_preset,
    )


def build_refined_plan_for_nodes(
    nodes, *, blueprint, family, object_id: str, job_id: str,
    revision_id: str, budget: str = "high", render_preview: bool = True,
    asymmetry_seed: int | None = 7, repair_silhouette_issues: bool = True,
    max_steps: int = 760, convention: str = WORLD_EXTENT,
    camera_preset: str | None = None,
) -> RefinedBuild:
    """Refine already-placed components.

    Creature blueprints come from the anatomy engine rather than the general
    composition engine, so refinement operates on placed nodes directly and
    works for both.
    """
    silhouette_before = analyze_silhouette(nodes)
    repairs: tuple[str, ...] = ()
    if repair_silhouette_issues and silhouette_before.findings:
        nodes, repairs = repair_silhouette(nodes, silhouette_before)

    refinement = refine_components(
        nodes, family=family, budget=budget,
        specification_id=f"refine-{object_id}",
        asymmetry_seed=asymmetry_seed, convention=convention,
    )

    # Derived from the repaired nodes, so the map describes the geometry that
    # is actually built rather than the pre-repair proposal.
    articulation = build_articulation(
        nodes, subject_id=object_id,
        family=getattr(family, "value", str(family)),
    )
    readiness = evaluate_articulation(articulation, len(nodes))

    token = _revision_token(revision_id)
    prefix = "".join(part.title() for part in object_id.split("-"))
    geometry_plan, materials, primary_names = compile_refinement_plan(
        refinement, plan_id=blueprint.blueprint_id, job_id=job_id,
        revision_id=revision_id, name_prefix=prefix, revision_token=token,
    )

    suffix = _revision_suffix(revision_id)
    steps: list[DesignStep] = []
    last: str | None = None

    def add(tool, arguments, description, component=None, role=None):
        nonlocal last
        step_id = f"r{len(steps) + 1:03d}"
        steps.append(DesignStep(
            step_id, tool, arguments, description,
            [last] if last else [], component, role,
        ))
        last = step_id

    subject_collection = f"GeneratedSubject_{suffix}"
    lighting_collection = f"GenerationLighting_{suffix}"
    camera_collection = f"GenerationCameras_{suffix}"
    for name, description in (
        (subject_collection, "generated-subject"),
        (lighting_collection, "generation-lighting"),
        (camera_collection, "generation-camera"),
    ):
        add("create_collection", {"name": name, "parent_collection": None},
            f"Create controlled {description} collection")

    def material_name(role: str) -> str:
        stem = "".join(part.title() for part in role.split("_"))
        return f"Gen{stem}_{suffix}"[:63]

    for role in dict.fromkeys(materials.values()):
        color, roughness, metallic = _material_parameters(role)
        add("create_material", {
            "name": material_name(role), "base_color": color,
            "roughness": roughness, "metallic": metallic,
        }, f"Create controlled {role} material")

    object_names: list[str] = []
    for operation in geometry_plan.operations:
        name = operation.arguments["name"]
        object_names.append(name)
        add(operation.tool_name, operation.arguments,
            f"Create refined {operation.semantic_role} ({operation.component_id})",
            operation.component_id, operation.semantic_role)
        add("assign_material", {
            "object_name": name,
            "material_name": material_name(materials[name]),
        }, f"Assign {materials[name]} to {name}",
            operation.component_id, operation.semantic_role)
        add("move_to_collection", {
            "object_name": name, "collection_name": subject_collection,
            "unlink_from_other_collections": True,
        }, f"Organize {name}", operation.component_id, operation.semantic_role)

    height = max(blueprint.dimensions[2], 1.0)
    lights = (
        ("GenerationKey", [-2.8, -3.6, height * 1.9], 640, [1, .93, .86], 3.2),
        ("GenerationFill", [3.0, -1.6, height * 1.2], 280, [.78, .85, 1], 2.8),
        ("GenerationRim", [-.6, 3.0, height * 1.6], 340, [1, .88, .74], 2.4),
    )
    subject_x = STAGE_OFFSET_X
    for name, location, energy, color, size in lights:
        light_name = f"{name}_{suffix}"
        add("create_light", {
            "name": light_name, "light_type": "AREA",
            "location": [location[0] + subject_x, location[1], location[2]],
            "rotation_degrees": [25, 0, 0], "energy": energy,
            "color": color, "size": size,
        }, f"Create refined studio {name}")
        add("move_to_collection", {
            "object_name": light_name, "collection_name": lighting_collection,
            "unlink_from_other_collections": True,
        }, f"Organize {name}")

    add("set_camera", {
        "name": "GenerationCamera", "location": [4, -6, 3],
        "rotation_degrees": [65, 0, 35], "create_if_missing": True,
        "make_active": True,
    }, "Create deterministic refined camera")
    add("move_to_collection", {
        "object_name": "GenerationCamera",
        "collection_name": camera_collection,
        "unlink_from_other_collections": True,
    }, "Organize generation camera")

    from general_3d_engine.camera import select_camera_framing

    # The output aspect ratio decides the rendered field of view, so the
    # render must be configured before the camera is fitted. Framing first
    # fitted the subject to Blender's default widescreen aspect and left the
    # subject small in a square preview.
    if render_preview:
        add("configure_render", {
            "engine": "BLENDER_EEVEE_NEXT", "resolution_x": 512,
            "resolution_y": 512, "resolution_percentage": 100,
            "samples": 32, "transparent_background": False,
            "file_format": "PNG",
        }, "Configure controlled refined preview")

    # Frame from the extent the parts actually occupy. A creature blueprint
    # carries its declared target scale, which does not know that wings make
    # the subject wide, so the camera looked at them edge-on.
    measured = tuple(
        max(
            1e-3,
            max(node.location[axis] + node.dimensions[axis] / 2 for node in nodes)
            - min(node.location[axis] - node.dimensions[axis] / 2 for node in nodes),
        )
        for axis in range(3)
    )
    framing = select_camera_framing(
        family, measured, preset_override=camera_preset,
    )
    add("frame_camera_on_objects", {
        "camera_name": "GenerationCamera",
        "object_names": list(primary_names[:64]),
        "margin": framing.margin,
        "view_direction": list(framing.view_direction),
    }, "Frame complete refined subject")

    add("isolate_revision_render", {
        "plan_id": blueprint.blueprint_id, "job_id": job_id,
        "revision_id": revision_id,
        "always_visible_object_names": [
            *(f"{name}_{suffix}" for name, *_ in lights), "GenerationCamera",
        ],
        "hide_unowned_objects": True,
    }, "Isolate this revision for rendering")

    if render_preview:
        add("render_preview", {
            "output_name": blueprint.blueprint_id, "overwrite": True,
            "diagnostic_mode": False,
        }, "Render controlled refined preview")

    if len(steps) > max_steps:
        raise ValueError(f"refined plan exceeds step limit {max_steps}")

    plan = DesignPlan(
        blueprint.blueprint_id,
        f"refined {getattr(family, 'value', family)}".replace("_", " "),
        steps,
    )
    return RefinedBuild(
        blueprint=blueprint, refinement=refinement, plan=plan,
        geometry_plan=geometry_plan, object_names=tuple(object_names),
        silhouette_before=silhouette_before, silhouette_repairs=repairs,
        articulation=articulation, articulation_readiness=readiness,
        nodes=tuple(nodes),
    )
