"""Compile typed semantic blueprints into existing confirmed safe Tool plans."""

from __future__ import annotations

from core.design_models import DesignPlan, DesignStep

from .models import GenerationBlueprint, GenerationDomain

_COLORS = {
    "primary_body": ([.045, .055, .07, 1], .28, .72),
    "secondary_body": ([.12, .14, .17, 1], .36, .45),
    "metal": ([.08, .09, .11, 1], .24, .82),
    "rubber": ([.025, .025, .025, 1], .78, 0),
    "emissive_hint": ([1, .48, .12, 1], .18, .05),
    # Creature hide: dark and largely desaturated, so a "dark fantasy" subject
    # renders as one under a strong key light. The saturated violet these were
    # read as pink plastic once lit, the same failure the architecture roles
    # were retuned for.
    "skin_primary": ([.055, .046, .062, 1], .66, .04),
    "skin_secondary": ([.098, .078, .102, 1], .56, .06),
    "horn": ([.12, .10, .08, 1], .42, .15),
    "claws": ([.08, .07, .065, 1], .5, .05),
    "eyes": ([1, .08, .015, 1], .18, .1),
    "mouth": ([.12, .012, .018, 1], .7, 0),
    # Wing membrane and its finger struts: dark and rough. The saturated
    # maroon this was picked up a warm specular sheen on the thin struts and
    # read as pink strips across an otherwise dark subject.
    "membrane": ([.052, .036, .043, 1], .72, .0),
}


def _material_parameters(role: str):
    """Resolve a material role, extending to the general material library."""
    if role in _COLORS:
        return _COLORS[role]
    from general_3d_engine.materials import material_parameters

    return material_parameters(role)


def _revision_suffix(revision_id: str) -> str:
    """Scene-name-safe suffix; object/collection names allow only letters,
    digits, spaces, underscores, and hyphens within 63 characters."""
    cleaned = "".join(
        character if character.isalnum() or character in "_-" else "_"
        for character in revision_id
    )
    return cleaned[:40] or "revision"


def compile_blueprint(
    blueprint: GenerationBlueprint, *, render_preview: bool = True,
    max_steps: int = 320, max_objects: int = 80,
    job_id: str = "standalone-job", revision_id: str = "standalone-revision",
    refinement_level: str = "refined",
) -> DesignPlan:
    from geometry_engine import (
        build_geometry_specification, compile_geometry_plan,
    )
    geometry_specification = build_geometry_specification(
        blueprint, refinement_level
    )
    geometry_plan = compile_geometry_plan(
        geometry_specification, blueprint, plan_id=blueprint.blueprint_id,
        job_id=job_id, revision_id=revision_id,
    )
    geometry_by_component = {
        operation.component_id: operation for operation in geometry_plan.operations
    }
    use_geometry_engine = job_id != "standalone-job"
    nodes = blueprint.component_graph.nodes
    if len(nodes) > max_objects:
        raise ValueError(f"Blueprint exceeds object limit {max_objects}")
    steps: list[DesignStep] = []
    last: str | None = None

    def add(tool, arguments, description, component=None, role=None):
        nonlocal last
        step_id = f"g{len(steps)+1:03d}"
        steps.append(DesignStep(
            step_id, tool, arguments, description,
            [last] if last else [], component, role,
        ))
        last = step_id

    # Collections, materials, and lights are revision-scoped so repeated
    # generations against one long-running Blender session do not collide.
    suffix = _revision_suffix(revision_id)
    subject_collection = f"GeneratedSubject_{suffix}"
    lighting_collection = f"GenerationLighting_{suffix}"
    camera_collection = f"GenerationCameras_{suffix}"
    add("create_collection", {
        "name": subject_collection, "parent_collection": None,
    }, "Create controlled generated-subject collection")
    add("create_collection", {
        "name": lighting_collection, "parent_collection": None,
    }, "Create controlled generation-lighting collection")
    add("create_collection", {
        "name": camera_collection, "parent_collection": None,
    }, "Create controlled generation-camera collection")

    def material_name(role: str) -> str:
        return f"Gen{''.join(part.title() for part in role.split('_'))}_{suffix}"

    for role in blueprint.material_roles:
        color, roughness, metallic = _material_parameters(role)
        add("create_material", {
            "name": material_name(role),
            "base_color": color, "roughness": roughness, "metallic": metallic,
        }, f"Create controlled {role} material")
    object_names: list[str] = []
    for node in nodes:
        name = node.generated_object_names[0]
        object_names.append(name)
        if use_geometry_engine:
            operation = geometry_by_component[node.component_id]
            add(operation.tool_name, operation.arguments,
                f"Create controlled profiled {node.semantic_role} ({node.component_id})",
                node.component_id, node.semantic_role)
        elif node.construction_strategy == "tapered_segment":
            start = node.attachment_point or (
                node.location[0], node.location[1],
                node.location[2]+node.dimensions[2]/2,
            )
            end = tuple(2*node.location[i]-start[i] for i in range(3))
            add("create_tapered_segment", {
                "name": name, "plan_id": blueprint.blueprint_id,
                "start": list(start), "end": list(end),
                "start_radius": max(node.dimensions[0], node.dimensions[1])/2,
                "end_radius": min(node.dimensions[0], node.dimensions[1])*.28,
                "segments": 16, "capped": True, "smooth": True,
            }, f"Create procedural {node.semantic_role} ({node.component_id})",
                node.component_id, node.semantic_role)
        else:
            add("create_primitive", {
                "primitive_type": node.construction_strategy, "name": name,
                "location": list(node.location),
                "rotation_degrees": list(node.rotation_degrees),
                "scale": [value/2 for value in node.dimensions],
            }, f"Create semantic {node.semantic_role} ({node.component_id})",
                node.component_id, node.semantic_role)
        add("assign_material", {
            "object_name": name,
            "material_name": material_name(node.material_role),
        }, f"Assign {node.material_role} to {node.component_id}",
            node.component_id, node.semantic_role)
        add("move_to_collection", {
            "object_name": name, "collection_name": subject_collection,
            "unlink_from_other_collections": True,
        }, f"Organize {node.component_id}", node.component_id,
            node.semantic_role)
        # Subdivision requires plan ownership, which only the geometry-engine
        # tools set; create_primitive carries no plan_id.
        if use_geometry_engine and refinement_level != "blockout" \
                and node.component_type in {"body", "neck", "head"}:
            add("add_controlled_subdivision", {
                "object_name": name, "plan_id": blueprint.blueprint_id,
                "levels": 1, "render_levels": 1,
                "modifier_name": "GenerationSubdivision",
            }, f"Smooth owned procedural {node.component_id}",
                node.component_id, node.semantic_role)
        elif node.component_type not in {"eye"}:
            add("add_bevel_modifier", {
                "object_name": name,
                "width": min(.035, min(node.dimensions)*.12),
                "segments": 2, "limit_method": "ANGLE",
                "angle_degrees": 30,
                "modifier_name": "GenerationBevel",
            }, f"Add controlled bevel to {node.component_id}",
                node.component_id, node.semantic_role)
    if blueprint.domain == GenerationDomain.HARD_SURFACE_PRODUCT:
        profile = "product_studio"
    elif blueprint.domain == GenerationDomain.GENERAL_OBJECT:
        profile = "general_studio"
    else:
        profile = "creature_dramatic"
    lights = (
        ("GenerationKey", [-3.2, -4.0, 4.2], 950, [1, .74, .52], 3.0),
        ("GenerationFill", [3.5, -1.8, 2.8], 380, [.48, .65, 1], 2.5),
        ("GenerationRim", [-1.0, 3.2, 3.5], 520, [.85, .22, .12], 2.0),
    )
    if profile == "product_studio":
        lights = (
            ("GenerationKey", [-2.5, -3.2, 3.2], 800, [1, .82, .66], 3.0),
            ("GenerationFill", [2.5, -1.2, 2.4], 450, [.7, .82, 1], 2.5),
            ("GenerationRim", [0, 2.5, 2.8], 300, [1, .65, .4], 2.0),
        )
    elif profile == "general_studio":
        # Neutral three-point studio: readable across metal, stone, and glass.
        height = max(blueprint.dimensions[2], 1.0)
        lights = (
            ("GenerationKey", [-2.8, -3.6, height*1.9], 640,
             [1, .93, .86], 3.2),
            ("GenerationFill", [3.0, -1.6, height*1.2], 280,
             [.78, .85, 1], 2.8),
            ("GenerationRim", [-.6, 3.0, height*1.6], 340, [1, .88, .74], 2.4),
        )
    subject_x = next(
        node.location[0] for node in nodes
        if node.component_id == blueprint.root_component
    )
    for name, location, energy, color, size in lights:
        # create_light auto-suffixes duplicate names, so an unscoped name
        # would make the following move_to_collection organize the previous
        # revision's light instead of this one.
        light_name = f"{name}_{suffix}"
        location = [location[0]+subject_x, location[1], location[2]]
        add("create_light", {
            "name": light_name, "light_type": "AREA", "location": location,
            "rotation_degrees": [25, 0, 0], "energy": energy,
            "color": color, "size": size,
        }, f"Create {profile} {name}")
        add("move_to_collection", {
            "object_name": light_name, "collection_name": lighting_collection,
            "unlink_from_other_collections": True,
        }, f"Organize {name}")
    add("set_camera", {
        "name": "GenerationCamera", "location": [4, -6, 3],
        "rotation_degrees": [65, 0, 35], "create_if_missing": True,
        "make_active": True,
    }, f"Create deterministic {profile} camera")
    add("move_to_collection", {
        "object_name": "GenerationCamera",
        "collection_name": camera_collection,
        "unlink_from_other_collections": True,
    }, "Organize generation camera")
    margin = 1.0
    if blueprint.domain == GenerationDomain.GENERAL_OBJECT:
        # Deterministic framing chosen from the object's family and measured
        # proportions so tall, wide, and architectural subjects all fill frame.
        from general_3d_engine.camera import select_camera_framing
        from general_3d_engine.models import ObjectFamily

        framing = select_camera_framing(
            ObjectFamily(blueprint.category), blueprint.dimensions
        )
        view = list(framing.view_direction)
        margin = framing.margin
    elif blueprint.domain == GenerationDomain.HARD_SURFACE_PRODUCT:
        view = [-.75, 1.0, -.42]
    else:
        view = [-.72, 1.0, -.32]
    # The output aspect ratio decides the rendered field of view, so the render
    # is configured before the camera is fitted; framing first fitted a square
    # preview to Blender's default widescreen aspect.
    if render_preview:
        add("configure_render", {
            "engine": "BLENDER_EEVEE_NEXT", "resolution_x": 512,
            "resolution_y": 512, "resolution_percentage": 100,
            "samples": 32, "transparent_background": False,
            "file_format": "PNG",
        }, "Configure controlled Eevee generation preview")
    add("frame_camera_on_objects", {
        "camera_name": "GenerationCamera", "object_names": object_names,
        "margin": margin, "view_direction": view,
    }, f"Frame complete {profile} subject")
    # Hide earlier revisions still present in a long-running Blender session so
    # only this revision's subject reaches the PNG, the MP4, and vision review.
    # Only the geometry-engine path stamps full ownership on every object, so
    # isolation would blank a standalone legacy-primitive render.
    if use_geometry_engine:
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
        }, "Render controlled generation preview")
    if len(steps) > max_steps:
        raise ValueError(f"Compiled plan exceeds step limit {max_steps}")
    return DesignPlan(
        blueprint.blueprint_id,
        f"{blueprint.style} {blueprint.category.replace('_', ' ')}",
        steps,
    )
