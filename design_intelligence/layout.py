"""Deterministic room-type placement, footprint validation, and scoring."""

from __future__ import annotations

import os
from dataclasses import replace
from math import hypot, sqrt

from .components import COMPONENT_LIBRARY
from .models import (
    ComponentInstance, ComponentPlan, DesignIntent, LayoutValidationResult,
    RoomSpecification, SpatialConstraint, StyleProfile,
)
from .composition import select_camera_candidate


def _instance(kind, index, name, dims, xyz, role, relationships=()):
    x, y, z = xyz
    w, d, _ = dims
    return ComponentInstance(
        f"{kind}_{index:02d}", kind, name, dims, xyz, (0, 0, 0),
        (x-w/2, x+w/2, y-d/2, y+d/2), role,
        COMPONENT_LIBRARY[kind].collection, relationships,
    )


def create_component_plan(
    intent: DesignIntent, room: RoomSpecification, style: StyleProfile, *,
    max_components: int | None = None,
) -> ComponentPlan:
    maximum = max_components or int(os.environ.get("BAA_MAX_COMPONENTS", "24"))
    requested = list(dict.fromkeys(intent.requested_components))
    if len(requested) > maximum:
        raise ValueError(f"Component count exceeds configured maximum {maximum}")
    w, d, h = room.width, room.depth, room.height
    components = [
        _instance("floor", 1, "Room_Floor", (w, d, .1), (0, 0, -.05), "floor"),
        _instance("wall", 1, "Room_BackWall", (w, .1, h),
                  (0, d/2, h/2), "wall"),
    ]
    placements = {
        "living_room": {
            # Offset the semantic zone from Blender's preserved factory origin.
            "sofa": ((1.75, d/2-0.6, 0), "fabric"),
            "coffee_table": ((1.75, d/2-2.0, 0), "wood"),
            "rug": ((1.75, d/2-1.45, .01), "accent"),
            "side_table": ((.25, d/2-.75, 0), "wood"),
            "floor_lamp": ((3.1, d/2-.65, 0), "metal"),
            "ceiling_light": ((0, 0, h-.1), "metal"),
        },
        "bedroom": {
            "bed": ((0, d/2-1.1, 0), "fabric"),
            "nightstand": ((-1.4, d/2-.5, 0), "wood"),
            "desk": ((w/2-1.0, 0, 0), "wood"),
            "chair": ((w/2-1.0, -1.0, 0), "primary_furniture"),
        },
        "office": {
            "desk": ((1.75, d/2-.55, 0), "wood"),
            "chair": ((1.75, d/2-1.55, 0), "primary_furniture"),
            "bookshelf": ((.4, .8, 1.0), "accent"),
            "floor_lamp": ((3.1, d/2-.5, 0), "metal"),
            "ceiling_light": ((0, 0, h-.1), "metal"),
        },
        "coffee_shop": {
            "counter": ((-w/2+1.8, d/2-.5, 0), "wood"),
            "cafe_table": ((1.4, .7, 0), "wood"),
            "chair": ((1.4, -.2, 0), "primary_furniture"),
            "ceiling_light": ((0, 0, h-.1), "metal"),
        },
    }[intent.room_type]
    counts: dict[str, int] = {}
    for kind in requested:
        if kind in {"floor", "wall", "camera_rig"}:
            continue
        if kind not in placements:
            raise ValueError(
                f"{kind} is not supported by the {intent.room_type} layout strategy"
            )
        counts[kind] = counts.get(kind, 0) + 1
        xyz, role = placements[kind]
        definition = COMPONENT_LIBRARY[kind]
        prefix = intent.room_type.replace("_", "").title()
        semantic = kind.replace("_", "").title()
        name = f"{prefix}_{semantic}"
        relationships = (
            SpatialConstraint("inside_room", name),
            SpatialConstraint("non_overlap", name),
        )
        components.append(_instance(
            kind, counts[kind], name, definition.default_dimensions,
            xyz, role, relationships,
        ))
    primary_kind = {
        "living_room": "sofa", "bedroom": "bed", "office": "desk",
        "coffee_shop": "counter",
    }[intent.room_type]
    primary = next((c for c in components if c.component_type == primary_kind),
                   components[2] if len(components) > 2 else components[0])
    constraints = tuple(
        constraint for component in components
        for constraint in component.relationships
    ) + (SpatialConstraint("preserve_walkway", primary.name,
                           minimum=float(os.environ.get(
                               "BAA_MINIMUM_WALKWAY", ".8"))),)
    initial = ComponentPlan(
        f"{intent.style}-{intent.room_type.replace('_','-')}", intent, room,
        style, tuple(components), constraints, "front_open",
        (primary.name,),
    )
    repaired = repair_component_plan(initial)
    primary_types = {
        "living_room": {"sofa", "coffee_table"},
        "bedroom": {"bed"},
        "office": {"desk", "chair", "bookshelf"},
        "coffee_shop": {"counter"},
    }[intent.room_type]
    selected, _ = select_camera_candidate(repaired.components, primary_types)
    return replace(
        repaired, camera_view_direction=selected.view_direction,
        camera_candidate=selected.name,
    )


def _resize(instance, dimensions, location=None):
    x, y, z = location or instance.location
    w, d, _ = dimensions
    return replace(
        instance, dimensions=dimensions, location=(x, y, z),
        bounding_box=(x-w/2, x+w/2, y-d/2, y+d/2),
    )


def repair_component_plan(plan: ComponentPlan, max_attempts: int = 3
                          ) -> ComponentPlan:
    """Apply bounded, reportable semantic proportion repairs."""
    components = list(plan.components)
    repairs: list[str] = list(plan.repairs)
    by_type = {item.component_type: item for item in components}
    for _ in range(max_attempts):
        changed = False
        sofa, table = by_type.get("sofa"), by_type.get("coffee_table")
        if sofa and table:
            sw, sd, _ = sofa.dimensions
            tw, td, th = table.dimensions
            corrected = (
                min(max(tw, sw*.45), sw*.75),
                min(td, sd*.60),
                min(th, .46),
            )
            if corrected != table.dimensions:
                fixed = _resize(table, corrected)
                components[components.index(table)] = fixed
                by_type["coffee_table"] = fixed
                repairs.append(
                    "Resized coffee_table to sofa-relative width/depth/height"
                )
                changed = True
        desk, chair = by_type.get("desk"), by_type.get("chair")
        if desk:
            room_area = (plan.room.usable_bounds[1]-plan.room.usable_bounds[0]) \
                * (plan.room.usable_bounds[3]-plan.room.usable_bounds[2])
            dw, dd, dh = desk.dimensions
            if dw*dd/room_area > .12:
                factor = sqrt(.12*room_area/(dw*dd))
                fixed = _resize(desk, (dw*factor, dd*factor, dh))
                components[components.index(desk)] = fixed
                by_type["desk"] = fixed
                desk = fixed
                repairs.append("Reduced desk to maximum room occupancy")
                changed = True
        if desk and chair:
            desired_y = desk.bounding_box[2] - chair.dimensions[1]/2 - .5
            if chair.bounding_box[3] > desk.bounding_box[2]-.45:
                fixed = _resize(
                    chair, chair.dimensions,
                    (chair.location[0], desired_y, chair.location[2]),
                )
                components[components.index(chair)] = fixed
                by_type["chair"] = fixed
                repairs.append("Moved chair forward to preserve desk clearance")
                changed = True
        rug = by_type.get("rug")
        if rug:
            room_area = plan.room.width*plan.room.depth
            rw, rd, rh = rug.dimensions
            if rw*rd/room_area > .35:
                factor = sqrt(.35*room_area/(rw*rd))
                fixed = _resize(rug, (rw*factor, rd*factor, rh))
                components[components.index(rug)] = fixed
                by_type["rug"] = fixed
                repairs.append("Reduced rug to controlled seating-zone occupancy")
                changed = True
        if not changed:
            break
    return replace(plan, components=tuple(components), repairs=tuple(repairs))


def _overlap(a, b, tolerance=.001):
    return min(a[1], b[1])-max(a[0], b[0]) > tolerance \
        and min(a[3], b[3])-max(a[2], b[2]) > tolerance


def _clearance(a, b):
    dx = max(a[0]-b[1], b[0]-a[1], 0)
    dy = max(a[2]-b[3], b[2]-a[3], 0)
    return hypot(dx, dy)


def validate_layout(plan: ComponentPlan) -> LayoutValidationResult:
    violations: list[str] = []
    warnings: list[str] = []
    bounds = {item.instance_id: item.bounding_box for item in plan.components}
    xmin, xmax, ymin, ymax = plan.room.usable_bounds
    physical = [
        item for item in plan.components
        if item.component_type not in {"floor", "wall", "rug", "ceiling_light",
                                       "floor_lamp"}
    ]
    for item in physical:
        a, b, c, d = item.bounding_box
        if a < xmin or b > xmax or c < ymin or d > ymax:
            violations.append(f"{item.name} is outside usable room bounds")
    clearances: dict[str, float] = {}
    for index, first in enumerate(physical):
        for second in physical[index+1:]:
            key = f"{first.instance_id}:{second.instance_id}"
            clearances[key] = _clearance(first.bounding_box, second.bounding_box)
            if _overlap(first.bounding_box, second.bounding_box):
                violations.append(f"{first.name} overlaps {second.name}")
    walkway = float(os.environ.get("BAA_MINIMUM_WALKWAY", ".8"))
    open_y = min((item.bounding_box[2] for item in physical), default=ymax)
    available = open_y - ymin
    clearances["primary_walkway"] = available
    if available < walkway:
        violations.append(
            f"Primary walkway {available:.2f}m is below {walkway:.2f}m"
        )
    requested = set(plan.intent.requested_components)
    present = {item.component_type for item in plan.components}
    coverage = len(requested & present) / max(1, len(requested)) * 100
    fit = 100 if not any("outside" in item for item in violations) else 0
    overlap_score = max(0, 100 - 25 * sum("overlaps" in v for v in violations))
    clearance_score = 100 if available >= walkway else max(0, available/walkway*100)
    style_score = 100 if all(
        item.material_role in plan.style.palette.roles
        for item in plan.components if item.material_role
    ) else 70
    composition = 100 if plan.composition_targets else 0
    usable_area = (xmax-xmin)*(ymax-ymin)
    occupancies = {
        item.instance_id: (
            (item.bounding_box[1]-item.bounding_box[0])
            * (item.bounding_box[3]-item.bounding_box[2]) / usable_area * 100
        ) for item in physical
    }
    furniture_occupancy = sum(occupancies.values())
    free_space = max(0, 100-furniture_occupancy)
    if any(value > 18 for value in occupancies.values()):
        violations.append("An individual component exceeds 18% floor occupancy")
    if furniture_occupancy > 45:
        violations.append("Furniture zone exceeds 45% floor occupancy")
    proportion_score = 100.0
    by_type = {item.component_type: item for item in plan.components}
    if "sofa" in by_type and "coffee_table" in by_type:
        sofa, table = by_type["sofa"], by_type["coffee_table"]
        ratios = (
            table.dimensions[0]/sofa.dimensions[0],
            table.dimensions[1]/sofa.dimensions[1],
        )
        if not .45 <= ratios[0] <= .75 or ratios[1] > .60 \
                or table.dimensions[2] > .46:
            violations.append("Coffee-table proportions violate sofa rules")
            proportion_score = 0
    primary_types = {
        "living_room": {"sofa", "coffee_table"},
        "bedroom": {"bed"},
        "office": {"desk", "chair", "bookshelf"},
        "coffee_shop": {"counter"},
    }[plan.intent.room_type]
    selected, candidates = select_camera_candidate(plan.components, primary_types)
    failed_rules = list(selected.failed_rules)
    required_camera_score = (
        75 if plan.intent.room_type in {"living_room", "office"} else 60
    )
    if selected.score < required_camera_score:
        violations.append("No camera candidate passed semantic composition rules")
    recognizability = 100 if all(
        len(COMPONENT_LIBRARY[item.component_type].required_subcomponents) >= 1
        for item in plan.components
    ) else 0
    scores = {
        "fit": fit, "overlap": overlap_score, "clearance": clearance_score,
        "style_consistency": style_score, "requested_component_coverage": coverage,
        "composition": composition, "semantic_proportion": proportion_score,
        "floor_occupancy": 100 if not any("occupancy" in v for v in violations)
        else 0,
        "camera_visibility": selected.score,
        "occlusion": max(0, 100-100*sum(selected.occlusion_ratios.values())
                         / max(1, len(selected.occlusion_ratios))),
        "foreground_dominance": max(
            0, 100-max(selected.screen_percentages.values(), default=0)*2.5
        ),
        "component_recognizability": recognizability,
    }
    total = sum(scores.values()) / len(scores)
    return LayoutValidationResult(
        not violations, tuple(violations), tuple(warnings), bounds, clearances,
        plan.intent.assumptions, scores, total,
        occupancies, furniture_occupancy, free_space,
        selected.screen_percentages, selected.occlusion_ratios,
        selected.name, {item.name: item.score for item in candidates},
        tuple(failed_rules), plan.repairs, 75.0,
    )
