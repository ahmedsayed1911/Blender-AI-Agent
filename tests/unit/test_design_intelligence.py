from __future__ import annotations

import json
import math

import pytest

from design_intelligence import (
    COMPONENT_LIBRARY, STYLE_PROFILES, compile_component_plan,
    create_component_plan, parse_design_intent, resolve_room_specification,
    resolve_style, validate_layout,
)
from design_intelligence.composition import (
    CANDIDATES, ScreenRect, overlap_ratio, project_component,
    select_camera_candidate,
)
from design_intelligence.layout import repair_component_plan
from design_intelligence.models import (
    COMPONENT_TYPES, ROOM_TYPES, STYLES, ColorPalette, DesignIntent,
)
from design_intelligence.validation import build_quality_report


def intent(room="living_room", style="scandinavian", components=None):
    components = components or ["sofa", "coffee_table", "rug", "side_table",
                                "floor_lamp"]
    return DesignIntent(
        "request", room, style, "intentional interior", tuple(components),
        assumptions=("default validated room dimensions", "no external assets"),
    )


def test_supported_catalogs_and_component_definitions_are_complete():
    assert set(STYLE_PROFILES) == set(STYLES)
    assert set(COMPONENT_LIBRARY) == set(COMPONENT_TYPES)
    assert set(ROOM_TYPES) == {
        "living_room", "bedroom", "office", "coffee_shop",
    }
    for definition in COMPONENT_LIBRARY.values():
        assert definition.construction_strategy == "safe_primitives"
        assert all(v > 0 for v in definition.default_dimensions)
        assert set(definition.supported_styles) == set(STYLES)


def test_strict_intent_json_and_unknown_rejection():
    raw = {
        "room_type": "living_room", "style": "scandinavian",
        "purpose": "seating", "requested_components": ["sofa"],
        "preferred_colors": [], "requested_features": [],
        "exclusions": [], "assumptions": ["default room"],
        "lighting_intent": "soft_warm",
    }
    parsed = parse_design_intent("request", json.dumps(raw))
    assert parsed.requested_components == ("sofa",)
    raw["requested_components"] = ["spaceship"]
    with pytest.raises(ValueError, match="Unsupported"):
        parse_design_intent("request", raw)
    raw["requested_components"] = ["sofa"]
    raw["code"] = "bpy.ops"
    with pytest.raises(ValueError, match="strict schema"):
        parse_design_intent("request", raw)


def test_palette_and_room_dimensions_are_strict():
    with pytest.raises(ValueError):
        ColorPalette({"wall": (math.nan, 0, 0, 1)})
    with pytest.raises(ValueError, match="width/depth"):
        resolve_room_specification(intent(), (1, 5, 2.7))
    with pytest.raises(ValueError, match="height"):
        resolve_room_specification(intent(), (5, 5, 20))


@pytest.mark.parametrize("room,style,components", [
    ("living_room", "scandinavian",
     ["sofa", "coffee_table", "rug", "side_table", "floor_lamp"]),
    ("office", "minimalist", ["desk", "chair", "bookshelf"]),
    ("bedroom", "modern", ["bed", "nightstand"]),
    ("coffee_shop", "industrial", ["counter", "cafe_table", "chair"]),
])
def test_deterministic_layout_inside_nonoverlap_and_walkway(
    room, style, components,
):
    selected = intent(room, style, components)
    spec = resolve_room_specification(selected)
    first = create_component_plan(selected, spec, resolve_style(style))
    second = create_component_plan(selected, spec, resolve_style(style))
    assert first == second
    result = validate_layout(first)
    assert result.valid, result.violations
    assert result.scores["fit"] == 100
    assert result.scores["overlap"] == 100
    assert result.clearance_measurements["primary_walkway"] >= .8
    assert result.total_score >= result.minimum_passing_score


def test_room_strategy_rejects_inapplicable_component_and_limits():
    selected = intent(components=["bed"])
    with pytest.raises(ValueError, match="not supported"):
        create_component_plan(
            selected, resolve_room_specification(selected),
            resolve_style(selected.style),
        )
    selected = intent(components=["sofa", "coffee_table"])
    with pytest.raises(ValueError, match="maximum"):
        create_component_plan(
            selected, resolve_room_specification(selected),
            resolve_style(selected.style), max_components=1,
        )


def test_semantic_compilation_reuses_materials_and_has_no_code_tools():
    selected = intent()
    semantic = create_component_plan(
        selected, resolve_room_specification(selected),
        resolve_style(selected.style),
    )
    plan = compile_component_plan(semantic, render_preview=True)
    tool_names = {step.tool_name for step in plan.steps}
    assert "execute_python" not in tool_names
    assert "delete_object" not in tool_names
    assert "render_preview" in tool_names
    assert "frame_camera_on_objects" in tool_names
    material_names = [
        step.arguments["name"] for step in plan.steps
        if step.tool_name == "create_material"
    ]
    assert len(material_names) == len(set(material_names))
    object_names = [
        step.arguments["name"] for step in plan.steps
        if step.tool_name in {"create_primitive", "create_light"}
    ]
    assert len(object_names) == len(set(object_names))
    assert all(step.semantic_component_id for step in plan.steps
               if step.tool_name == "create_primitive")


def test_generated_object_and_step_limits():
    selected = intent()
    semantic = create_component_plan(
        selected, resolve_room_specification(selected),
        resolve_style(selected.style),
    )
    with pytest.raises(ValueError, match="object count"):
        compile_component_plan(semantic, max_objects=2)
    with pytest.raises(ValueError, match="step count"):
        compile_component_plan(semantic, max_steps=2)


def test_semantic_completeness_detects_missing_component():
    selected = intent(components=["sofa"])
    semantic = create_component_plan(
        selected, resolve_room_specification(selected),
        resolve_style(selected.style),
    )
    layout = validate_layout(semantic)
    report = build_quality_report(
        semantic, layout,
        existing_names={"Room_Floor_Surface", "Room_BackWall_Surface"},
        render_content_valid=True,
    )
    assert not report.valid
    assert report.semantic_completeness < 100


def test_living_room_semantic_ratios_occupancy_and_camera_metrics():
    selected = intent()
    plan = create_component_plan(
        selected, resolve_room_specification(selected),
        resolve_style(selected.style),
    )
    by_type = {item.component_type: item for item in plan.components}
    sofa, table = by_type["sofa"], by_type["coffee_table"]
    assert .45 <= table.dimensions[0]/sofa.dimensions[0] <= .75
    assert table.dimensions[1]/sofa.dimensions[1] <= .60
    assert table.dimensions[2] <= .46
    result = validate_layout(plan)
    assert max(result.occupancy_percentages.values()) <= 18
    assert result.furniture_zone_occupancy <= 45
    assert result.free_space_percentage >= 55
    assert result.selected_camera_candidate in CANDIDATES
    assert result.scores["camera_visibility"] >= 75
    assert result.scores["semantic_proportion"] == 100


def test_oversized_scandinavian_table_fails_then_repairs():
    selected = intent()
    plan = create_component_plan(
        selected, resolve_room_specification(selected),
        resolve_style(selected.style),
    )
    table = next(item for item in plan.components
                 if item.component_type == "coffee_table")
    oversized = table.__class__(
        table.instance_id, table.component_type, table.name, (3.0, 1.4, .7),
        table.location, table.rotation_degrees,
        (-1.5, 1.5, table.bounding_box[2], table.bounding_box[2]+1.4),
        table.material_role, table.collection, table.relationships,
        table.generated_objects,
    )
    broken = plan.__class__(
        plan.plan_id, plan.intent, plan.room, plan.style,
        tuple(oversized if item is table else item for item in plan.components),
        plan.constraints, plan.camera_side, plan.composition_targets,
        plan.camera_view_direction, plan.camera_candidate, (),
    )
    assert not validate_layout(broken).valid
    repaired = repair_component_plan(broken)
    assert validate_layout(repaired).valid
    assert repaired.repairs


def test_projected_bounds_overlap_and_candidate_scoring():
    selected = intent()
    plan = create_component_plan(
        selected, resolve_room_specification(selected),
        resolve_style(selected.style),
    )
    sofa = next(item for item in plan.components if item.component_type == "sofa")
    rect = project_component(sofa, (0, -8, 4), (0, 1, .8))
    assert rect and 0 < rect.area < 1
    subject = ScreenRect(.2, .8, .2, .8, 5)
    foreground = ScreenRect(.3, .7, .3, .7, 3)
    assert overlap_ratio(subject, foreground) == pytest.approx(4/9)
    best, candidates = select_camera_candidate(
        plan.components, {"sofa", "coffee_table"}
    )
    assert len(candidates) >= 4
    assert best.score == max(item.score for item in candidates)
    assert not best.failed_rules


def test_recognizable_component_structures():
    assert "seat_cushion" in COMPONENT_LIBRARY["sofa"].required_subcomponents
    assert len(COMPONENT_LIBRARY["bookshelf"].required_subcomponents) >= 7
    assert set(COMPONENT_LIBRARY["desk"].required_subcomponents) >= {
        "top", "leg_1", "leg_2", "leg_3", "leg_4",
    }
