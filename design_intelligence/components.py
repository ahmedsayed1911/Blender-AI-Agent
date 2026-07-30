"""Local semantic component library and safe Tool-step compiler."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from core.design_models import DesignPlan, DesignStep
from .models import (
    COMPONENT_TYPES, STYLES, ComponentDefinition, ComponentInstance,
    ComponentPlan,
)


def _definition(kind, dims, limits, anchor, parts, roles, collection, bevel=.04):
    minimum, maximum = limits
    return ComponentDefinition(
        kind, "safe_primitives", dims, minimum, maximum, anchor, parts,
        STYLES, (kind, "interior", "primitive-built"), roles, collection, bevel,
    )


COMPONENT_LIBRARY = {
    "floor": _definition("floor", (6, 5, .1), ((2, 2, .05), (20, 20, .3)),
                         "room", ("surface",), ("floor",), "Architecture", 0),
    "wall": _definition("wall", (6, .1, 2.7), ((2, .05, 2.2), (20, .4, 6)),
                        "wall", ("panel",), ("wall",), "Architecture", 0),
    "sofa": _definition("sofa", (2.2, .9, .9), ((1.6, .7, .7), (3.2, 1.2, 1.2)),
                        "wall", ("base", "seat_cushion", "back", "left_arm", "right_arm"),
                        ("fabric",), "Furniture", .06),
    "coffee_table": _definition("coffee_table", (1.2, .65, .42),
                        ((.6, .4, .3), (2, 1.2, .55)), "primary",
                        ("top", "leg_1", "leg_2", "leg_3", "leg_4"),
                        ("wood",), "Furniture", .035),
    "side_table": _definition("side_table", (.5, .5, .5),
                        ((.3, .3, .3), (.8, .8, .8)), "beside",
                        ("top", "leg_1", "leg_2", "leg_3", "leg_4"),
                        ("wood",), "Furniture", .025),
    "bed": _definition("bed", (2.1, 1.7, .65), ((1.8, .9, .5), (2.4, 2.2, 1)),
                        "wall", ("frame", "mattress", "headboard"),
                        ("wood", "fabric"), "Furniture", .04),
    "nightstand": _definition("nightstand", (.5, .45, .55),
                        ((.3, .3, .35), (.8, .7, .8)), "beside", ("body",),
                        ("wood",), "Furniture", .03),
    "desk": _definition("desk", (1.6, .75, .75), ((1, .55, .72), (2.5, 1, .8)),
                        "wall", ("top", "leg_1", "leg_2", "leg_3", "leg_4"),
                        ("wood", "metal"), "Furniture", .035),
    "chair": _definition("chair", (.55, .55, .9), ((.4, .4, .75), (.8, .8, 1.2)),
                        "work_surface", ("seat", "back", "leg_1", "leg_2",
                        "leg_3", "leg_4"), ("primary_furniture",), "Furniture", .03),
    "bookshelf": _definition("bookshelf", (1.2, .35, 2),
                        ((.6, .25, 1), (2.5, .6, 2.6)), "wall",
                        ("left_side", "right_side", "top", "bottom",
                         "shelf_1", "shelf_2", "shelf_3"),
                        ("wood",), "Furniture", .03),
    "rug": _definition("rug", (3, 2.2, .02), ((1, .8, .01), (6, 5, .08)),
                        "zone", ("surface",), ("accent",), "Decor", .01),
    "floor_lamp": _definition("floor_lamp", (.4, .4, 1.7),
                        ((.25, .25, 1), (.8, .8, 2.4)), "beside",
                        ("light",), ("metal",), "Lighting", 0),
    "ceiling_light": _definition("ceiling_light", (.5, .5, .1),
                        ((.2, .2, .05), (2, 2, .5)), "ceiling",
                        ("light",), ("metal",), "Lighting", 0),
    "counter": _definition("counter", (3, .8, 1.05),
                        ((1.5, .6, .9), (6, 1.2, 1.2)), "wall", ("body", "top"),
                        ("wood", "metal"), "Furniture", .04),
    "cafe_table": _definition("cafe_table", (.8, .8, .75),
                        ((.5, .5, .65), (1.2, 1.2, .9)), "zone", ("top", "base"),
                        ("wood", "metal"), "Furniture", .03),
    "camera_rig": _definition("camera_rig", (.1, .1, .1),
                        ((.1, .1, .1), (.1, .1, .1)), "open_side", ("camera",),
                        (), "Cameras", 0),
}
assert set(COMPONENT_LIBRARY) == set(COMPONENT_TYPES)


def _cube(step_id, name, location, scale, component, role, dependencies=()):
    return DesignStep(
        step_id, "create_primitive",
        {"primitive_type": "cube", "name": name, "location": list(location),
         "rotation_degrees": [0, 0, 0], "scale": list(scale)},
        f"Create {name}", list(dependencies),
        semantic_component_id=component, generated_object_role=role,
    )


def _parts(instance: ComponentInstance):
    x, y, z = instance.location
    w, d, h = instance.dimensions
    prefix = instance.name
    kind = instance.component_type
    if kind in {"floor", "wall", "rug"}:
        return [("Surface", (x, y, z), (w/2, d/2, h/2))]
    if kind == "bookshelf":
        parts = [
            ("LeftSide", (x-w/2+.035, y, h/2), (.035, d/2, h/2)),
            ("RightSide", (x+w/2-.035, y, h/2), (.035, d/2, h/2)),
            ("Bottom", (x, y, .035), (w/2, d/2, .035)),
            ("Top", (x, y, h-.035), (w/2, d/2, .035)),
        ]
        for index, shelf_z in enumerate((h*.25, h*.5, h*.75), 1):
            parts.append((f"Shelf{index}", (x, y, shelf_z),
                          (w/2-.035, d/2, .025)))
        return parts
    if kind == "sofa":
        return [
            ("Base", (x, y, .27), (w/2, d/2, .18)),
            ("SeatCushion", (x, y-d*.05, .49), (w*.40, d*.40, .08)),
            ("Back", (x, y+d*.38, .78), (w/2, .11, .48)),
            ("LeftArm", (x-w*.46, y, .58), (.10, d/2, .32)),
            ("RightArm", (x+w*.46, y, .58), (.10, d/2, .32)),
        ]
    if kind in {"coffee_table", "side_table"}:
        parts = [("Top", (x, y, h), (w/2, d/2, .06))]
        for index, (sx, sy) in enumerate(((-1,-1),(1,-1),(-1,1),(1,1)), 1):
            parts.append((f"Leg{index}", (x+sx*(w/2-.08), y+sy*(d/2-.08), h/2),
                          (.055, .055, h/2)))
        return parts
    if kind == "desk":
        parts = [("Top", (x, y, h), (w/2, d/2, .035))]
        for index, (sx, sy) in enumerate(((-1,-1),(1,-1),(-1,1),(1,1)), 1):
            parts.append((f"Leg{index}", (
                x+sx*(w/2-.08), y+sy*(d/2-.08), h/2,
            ), (.045, .045, h/2)))
        return parts
    if kind == "chair":
        parts = [
            ("Seat", (x, y, .47), (w/2, d/2, .06)),
            ("Back", (x, y+d*.42, .72), (w/2, .05, .3)),
        ]
        for index, (sx, sy) in enumerate(((-1,-1),(1,-1),(-1,1),(1,1)), 1):
            parts.append((f"Leg{index}", (x+sx*(w/2-.06), y+sy*(d/2-.06), .23),
                          (.04, .04, .23)))
        return parts
    if kind == "bed":
        return [
            ("Frame", (x, y, .25), (w/2, d/2, .22)),
            ("Mattress", (x, y, .55), (w*.47, d*.47, .16)),
            ("Headboard", (x, y+d*.48, .75), (w/2, .08, .75)),
        ]
    if kind == "nightstand":
        return [("Body", (x, y, h/2), (w/2, d/2, h/2))]
    if kind == "counter":
        return [("Body", (x, y, h/2), (w/2, d/2, h/2)),
                ("Top", (x, y, h+.04), (w*.52, d*.52, .05))]
    if kind == "cafe_table":
        return [("Top", (x, y, h), (w/2, d/2, .05)),
                ("Base", (x, y, h/2), (.12, .12, h/2))]
    return []


def compile_component_plan(
    plan: ComponentPlan, *, render_preview: bool = True,
    max_objects: int = 80, max_steps: int = 180,
) -> DesignPlan:
    """Compile semantic components exclusively to registered safe Tool calls."""
    steps: list[DesignStep] = []
    last: str | None = None
    def add(tool, args, description, component="", role=""):
        nonlocal last
        step_id = f"s{len(steps)+1:03d}"
        steps.append(DesignStep(
            step_id, tool, args, description, [last] if last else [],
            semantic_component_id=component or None,
            generated_object_role=role or None,
        ))
        last = step_id
        return step_id

    for collection in ("Architecture", "Furniture", "Decor", "Lighting", "Cameras"):
        add("create_collection", {"name": collection, "parent_collection": None},
            f"Create semantic {collection} collection")
    used_roles = {
        component.material_role for component in plan.components
        if component.material_role
    }
    for role in sorted(used_roles):
        rgba = plan.style.palette.roles[role]
        add("create_material", {
            "name": f"{plan.style.style_name.title()}{role.title().replace('_','')}Material",
            "base_color": list(rgba), "roughness": .62,
            "metallic": .65 if role == "metal" else 0,
        }, f"Create shared {role} material")
    generated: list[str] = []
    composition_objects: list[str] = []
    for component in plan.components:
        definition = COMPONENT_LIBRARY[component.component_type]
        if component.component_type in {"floor_lamp", "ceiling_light"}:
            light_z = (
                component.location[2]
                if component.component_type == "ceiling_light"
                else component.dimensions[2]
            )
            add("create_light", {
                "name": f"{component.name}_Light", "light_type": "AREA",
                "location": [
                    component.location[0], component.location[1], light_z,
                ],
                "rotation_degrees": [0, 0, 0], "energy": 350,
                "color": list(plan.style.palette.roles["light_warm"][:3]),
                "size": .8,
            }, f"Create {component.name}", component.instance_id, "light")
            generated.append(f"{component.name}_Light")
            continue
        for role, location, scale in _parts(component):
            name = f"{component.name}_{role}"
            create_id = f"s{len(steps)+1:03d}"
            steps.append(_cube(
                create_id, name, location, scale, component.instance_id,
                role.lower(), [last] if last else (),
            ))
            last = create_id
            generated.append(name)
            if component.collection in {"Furniture", "Decor"}:
                composition_objects.append(name)
            if component.material_role:
                material = (
                    f"{plan.style.style_name.title()}"
                    f"{component.material_role.title().replace('_','')}Material"
                )
                add("assign_material", {"object_name": name,
                    "material_name": material}, f"Assign {component.material_role}",
                    component.instance_id, role.lower())
            add("move_to_collection", {
                "object_name": name, "collection_name": component.collection,
                "unlink_from_other_collections": True,
            }, f"Organize {name}", component.instance_id, role.lower())
            if definition.suggested_bevel > 0 and scale[2] > .02:
                add("add_bevel_modifier", {
                    "object_name": name, "width": definition.suggested_bevel,
                    "segments": 3, "limit_method": "ANGLE",
                    "angle_degrees": 30, "modifier_name": "AI_Bevel",
                }, f"Softly bevel {name}", component.instance_id, role.lower())
    if len(generated) > max_objects:
        raise ValueError(f"Generated object count exceeds {max_objects}")
    # Explicit style-aware lights.
    light_energy = (900, 350, 220) if plan.style.style_name != "industrial" \
        else (1100, 180, 300)
    for name, location, energy, color in (
        ("KeyLight", [-2.5, -2.5, 4.0], light_energy[0], "light_warm"),
        ("FillLight", [3.0, -1.0, 3.0], light_energy[1], "light_cool"),
        ("RimLight", [0.0, 3.0, 3.8], light_energy[2], "light_warm"),
    ):
        add("create_light", {
            "name": name, "light_type": "AREA", "location": location,
            "rotation_degrees": [25, 0, 0], "energy": energy,
            "color": list(plan.style.palette.roles[color][:3]), "size": 3.0,
        }, f"Create style-aware {name}", "lighting", name.lower())
        add("move_to_collection", {
            "object_name": name, "collection_name": "Lighting",
            "unlink_from_other_collections": True,
        }, f"Organize {name}", "lighting", name.lower())
    add("set_camera", {
        "name": "SceneCamera", "location": [0, -10, 6],
        "rotation_degrees": [60, 0, 0], "create_if_missing": True,
        "make_active": True,
    }, "Create semantic camera rig", "camera_rig", "camera")
    add("move_to_collection", {
        "object_name": "SceneCamera", "collection_name": "Cameras",
        "unlink_from_other_collections": True,
    }, "Organize camera", "camera_rig", "camera")
    targets = composition_objects or generated
    add("frame_camera_on_objects", {
        "camera_name": "SceneCamera", "object_names": targets,
        "margin": 1.25, "view_direction": list(plan.camera_view_direction),
    }, "Frame semantic primary subjects", "camera_rig", "framing")
    if render_preview:
        add("configure_render", {
            "engine": "BLENDER_EEVEE_NEXT", "resolution_x": 512,
            "resolution_y": 512, "resolution_percentage": 100, "samples": 32,
            "transparent_background": False, "file_format": "PNG",
        }, "Configure safe Eevee preview")
        add("render_preview", {
            "output_name": plan.plan_id, "overwrite": True,
            "diagnostic_mode": False,
        }, "Render controlled semantic preview")
    if len(steps) > max_steps:
        raise ValueError(f"Generated step count exceeds {max_steps}")
    return DesignPlan(plan.plan_id, f"{plan.style.style_name.title()} "
                      f"{plan.intent.room_type.replace('_', ' ')}", steps)
