import json

import pytest

from general_3d_engine import (
    ObjectFamily, PatternRequest, build_from_requests, build_object,
    build_structural_quality_report, classify_family, compile_to_component_nodes,
    expand_pattern, match_family, measure_bounds, parse_structure_plan,
    place_components, resolve_material_role, resolve_structure,
    select_camera_framing, validate_object_specification,
)
from general_3d_engine.adapter import (
    blueprint_from_specification, supported_animation_presets,
)
from general_3d_engine.grammar import GeometryHint
from general_3d_engine.limits import (
    MAX_COMPONENTS, MAX_DEPTH, MAX_PATTERN_REQUESTS, MAX_RADIAL_COUNT,
)
from general_3d_engine.materials import MATERIAL_LIBRARY
from generation_engine.validation import validate_blueprint

SWORD = "Create a medieval longsword with a steel blade and leather grip."
ROBOT = "Create a futuristic battle robot with armored shoulders."
SHIP = "Create a small sci-fi spaceship with cockpit, wings and engines."
CASTLE = "Create a fantasy castle with towers, walls and a large gate."
CHEST = "Create a treasure chest with metal bands and a raised lid."


# --- semantic models and hierarchy -----------------------------------------

@pytest.mark.parametrize("prompt,family", [
    (SWORD, ObjectFamily.BLADED_TOOL),
    (ROBOT, ObjectFamily.MECHANICAL_FIGURE),
    (SHIP, ObjectFamily.VEHICLE),
    (CASTLE, ObjectFamily.ARCHITECTURE),
    (CHEST, ObjectFamily.CONTAINER),
])
def test_prompts_classify_to_distinct_families(prompt, family):
    assert classify_family(prompt) is family
    assert match_family(prompt) is family


def test_unknown_prompt_has_no_family_match():
    assert match_family("something entirely unheard of") is None
    assert classify_family("something entirely unheard of") is ObjectFamily.PRODUCT


@pytest.mark.parametrize("prompt", [SWORD, ROBOT, SHIP, CASTLE, CHEST])
def test_every_family_builds_a_valid_specification(prompt):
    specification = build_object(prompt)
    result = validate_object_specification(specification)
    assert result.valid, result.errors
    assert len(specification.components) <= MAX_COMPONENTS
    assert specification.root_id
    ids = [c.component_id for c in specification.components]
    assert len(ids) == len(set(ids))


def test_families_produce_structurally_different_objects():
    shapes = {}
    for prompt in (SWORD, ROBOT, SHIP, CASTLE, CHEST):
        specification = build_object(prompt)
        shapes[prompt] = (
            frozenset(c.semantic_role for c in specification.components),
            len(specification.components),
        )
    roles = [value[0] for value in shapes.values()]
    for index, first in enumerate(roles):
        for second in roles[index + 1:]:
            assert first != second, "families must not collapse to one shape"


def test_hierarchy_depth_and_single_root_enforced():
    specification = build_object(ROBOT)
    parents = {c.component_id: c.parent_id for c in specification.components}
    roots = [key for key, value in parents.items() if value is None]
    assert len(roots) == 1
    for component_id in parents:
        depth, current = 0, component_id
        while parents[current] is not None:
            current = parents[current]
            depth += 1
        assert depth <= MAX_DEPTH


# --- composition grammar ----------------------------------------------------

def test_bilateral_pattern_mirrors_and_groups():
    produced = expand_pattern(PatternRequest(
        pattern="bilateral_appendages", role="wing", parent_id="hull",
        material_role="metal", size=(.5, .3, .1), spread=.6, count=2,
    ))
    assert len(produced) == 2
    assert {component.mirror_sign for component in produced} == {1, -1}
    assert produced[0].symmetry_group == produced[1].symmetry_group
    assert produced[0].relative_offset[1] == -produced[1].relative_offset[1]


def test_radial_pattern_is_bounded():
    produced = expand_pattern(PatternRequest(
        pattern="radial_appendages", role="fin", parent_id="body",
        material_role="metal", size=(.2, .2, .4), spread=.5,
        count=MAX_RADIAL_COUNT + 20,
    ))
    assert len(produced) == MAX_RADIAL_COUNT


def test_chain_and_stack_patterns_link_sequentially():
    chain = expand_pattern(PatternRequest(
        pattern="segmented_chain", role="barrel", parent_id="body",
        material_role="metal", size=(.3, .2, .2), count=3, taper=.8,
    ))
    assert [c.parent_id for c in chain] == ["body", "barrel_1", "barrel_2"]
    stack = expand_pattern(PatternRequest(
        pattern="stacked_sections", role="tier", parent_id="base",
        material_role="stone", size=(1, 1, .5), count=3, taper=.9,
    ))
    assert [c.parent_id for c in stack] == ["base", "tier_1", "tier_2"]
    assert stack[2].relative_size[0] < stack[0].relative_size[0]


def test_unknown_pattern_is_rejected():
    with pytest.raises(ValueError, match="Unsupported composition pattern"):
        expand_pattern(PatternRequest(
            pattern="execute_python", role="x", parent_id=None,
            material_role="metal", size=(1, 1, 1),
        ))


def test_pattern_request_budget_is_enforced():
    root = PatternRequest("single", "root", None, "metal", (1, 1, 1))
    parts = tuple(
        PatternRequest("single", f"part_{index}", "root", "metal", (.1, .1, .1))
        for index in range(MAX_PATTERN_REQUESTS + 2)
    )
    with pytest.raises(ValueError, match="pattern request count"):
        build_from_requests(
            "too-big", ObjectFamily.PRODUCT, "x", (1, 1, 1), root, parts
        )


def test_solo_radial_part_is_not_a_symmetry_group():
    specification = build_from_requests(
        "solo", ObjectFamily.PRODUCT, "x", (1, 1, 1),
        PatternRequest("single", "body", None, "metal", (.5, .5, .5)),
        (PatternRequest(
            "radial_appendages", "fin", "body", "metal", (.1, .1, .3),
            count=1, spread=.4,
        ),),
    )
    assert specification.symmetry_groups == ()
    assert all(c.symmetry_group is None for c in specification.components)


# --- structure planner ------------------------------------------------------

def _plan(**overrides):
    plan = {
        "family": "vehicle",
        "root": {
            "pattern": "axial_body", "role": "hull", "parent": None,
            "material": "metal", "size": [1.2, .5, .4], "offset": [0, 0, .6],
            "count": 1,
        },
        "parts": [{
            "pattern": "bilateral_appendages", "role": "wing", "parent": "hull",
            "material": "metal", "size": [.7, .5, .06], "offset": [0, 0, .6],
            "count": 2, "spread": .6,
        }],
    }
    plan.update(overrides)
    return plan


def test_planner_accepts_a_valid_structure():
    family, root, parts = parse_structure_plan(json.dumps(_plan()))
    assert family is ObjectFamily.VEHICLE
    assert root.parent_id is None and root.role == "hull"
    assert parts[0].pattern == "bilateral_appendages"


def test_planner_rejects_code_and_unknown_fields():
    with pytest.raises(ValueError, match="Unknown structure plan fields"):
        parse_structure_plan(_plan(script="import bpy"))
    with pytest.raises(ValueError, match="Unknown structure fields"):
        parse_structure_plan(_plan(root={
            "pattern": "single", "role": "hull", "parent": None,
            "material": "metal", "size": [1, 1, 1], "offset": [0, 0, 0],
            "bpy_code": "bpy.ops.object.delete()",
        }))


def test_planner_rejects_malformed_and_unsupported_input():
    with pytest.raises(ValueError, match="Malformed structure plan"):
        parse_structure_plan("{not json")
    with pytest.raises(ValueError, match="Unsupported object family"):
        parse_structure_plan(_plan(family="weapon_of_mass_destruction"))
    with pytest.raises(TypeError):
        parse_structure_plan(12345)


def test_planner_clamps_hostile_numbers():
    _, root, parts = parse_structure_plan(_plan(parts=[{
        "pattern": "radial_appendages", "role": "fin", "parent": "hull",
        "material": "metal", "size": [9999, 9999, 9999],
        "offset": [0, 0, 0], "count": 999, "spread": 900,
    }]))
    assert all(value <= 4.0 for value in parts[0].size)
    assert parts[0].count <= MAX_RADIAL_COUNT
    assert parts[0].spread <= 4.0


def test_planner_requires_an_explicit_count():
    """Optional count silently defaulted to 1, so 'three engines' built one."""
    part = {
        "pattern": "radial_appendages", "role": "engine", "parent": "hull",
        "material": "metal", "size": [.2, .2, .4], "offset": [0, 0, 0],
    }
    with pytest.raises(ValueError, match="Missing structure fields"):
        parse_structure_plan(_plan(parts=[part]))
    _, _, parts = parse_structure_plan(_plan(parts=[{**part, "count": 3}]))
    assert parts[0].count == 3


def test_planner_reattaches_dangling_parents():
    _, root, parts = parse_structure_plan(_plan(parts=[{
        "pattern": "single", "role": "fin", "parent": "does_not_exist",
        "material": "metal", "size": [.2, .2, .2], "offset": [0, 0, 0],
        "count": 1,
    }]))
    assert parts[0].parent_id == root.role


def test_unsafe_material_falls_back_to_allowlist():
    assert resolve_material_role("../../etc/passwd") in MATERIAL_LIBRARY
    assert resolve_material_role("") in MATERIAL_LIBRARY
    assert resolve_material_role("cockpit") == "glass"
    assert resolve_material_role("steel") == "steel"


# --- resolver policy --------------------------------------------------------

def test_known_family_prefers_deterministic_recipe():
    resolution = resolve_structure(SWORD, json.dumps(_plan()))
    assert resolution.source == "deterministic_recipe"
    assert resolution.specification.family is ObjectFamily.BLADED_TOOL


def test_unknown_prompt_uses_validated_planner_structure():
    resolution = resolve_structure("Create an unfamiliar contraption",
                                   json.dumps(_plan()))
    assert resolution.source == "planner"
    assert resolution.specification.family is ObjectFamily.VEHICLE


def test_invalid_planner_output_falls_back_deterministically():
    resolution = resolve_structure("Create an unfamiliar contraption",
                                   "{broken json")
    assert resolution.source == "deterministic_fallback"
    assert resolution.planner_rejected_reason
    assert validate_object_specification(resolution.specification).valid


# --- layout, grounding, materials, camera -----------------------------------

@pytest.mark.parametrize("prompt", [SWORD, ROBOT, SHIP, CASTLE, CHEST])
def test_objects_rest_on_the_ground_plane(prompt):
    specification = build_object(prompt)
    placements, _ = place_components(specification)
    lowest = min(
        location[2] - dimensions[2] / 2
        for location, dimensions in placements.values()
    )
    assert lowest == pytest.approx(0.0, abs=1e-6)


@pytest.mark.parametrize("prompt", [SWORD, ROBOT, SHIP, CASTLE, CHEST])
def test_structural_report_is_clean_and_disclaims_artistic_quality(prompt):
    specification = build_object(prompt)
    placements, _ = place_components(specification)
    report = build_structural_quality_report(specification, placements)
    assert report.structurally_valid
    assert not report.ground_penetration_ids
    assert not report.floating_component_ids
    assert report.artistic_quality_assessed is False


def test_floating_part_is_detected_and_reattached():
    """A planner can float a part free of the object; policy pulls it back."""
    from general_3d_engine.layout import detached_components

    specification = build_from_requests(
        "floater", ObjectFamily.ARCHITECTURE, "x", (1, 1, 1),
        PatternRequest("single", "base", None, "stone", (1, 1, .4),
                       offset=(0, 0, .2), grounded=True),
        (PatternRequest("single", "hub", "base", "dark_wood", (.3, .3, .3),
                        offset=(0, 0, 6.0)),),
    )
    raw, _ = place_components(specification, unit_scale=1.0)
    assert not detached_components(specification, raw)

    report = build_structural_quality_report(specification, raw)
    assert report.structurally_valid
    hub_location = raw["hub"][0]
    assert hub_location[2] < 6.0, "detached part should have been pulled in"


def test_parts_bridged_by_siblings_are_not_treated_as_detached():
    """A robot foot parents to the pelvis but is bridged by thigh and shin."""
    from general_3d_engine.layout import detached_components

    specification = build_object(ROBOT)
    placements, _ = place_components(specification)
    assert not detached_components(specification, placements)
    feet = [
        component_id for component_id in placements if "foot" in component_id
    ]
    assert feet
    for foot in feet:
        location, dimensions = placements[foot]
        assert location[2] - dimensions[2] / 2 == pytest.approx(0.0, abs=1e-6)


def test_camera_presets_follow_family_and_proportion():
    assert select_camera_framing(
        ObjectFamily.ARCHITECTURE, (3, 3, 5)
    ).preset == "elevated_architectural"
    assert select_camera_framing(
        ObjectFamily.VEHICLE, (4, 3, 1)
    ).preset == "wide_three_quarter"
    assert select_camera_framing(
        ObjectFamily.PRODUCT, (.2, .2, 2)
    ).preset == "tall_three_quarter"


def test_material_roles_resolve_within_the_allowlist():
    for prompt in (SWORD, ROBOT, SHIP, CASTLE, CHEST):
        nodes = compile_to_component_nodes(build_object(prompt))
        assert all(node.material_role in MATERIAL_LIBRARY for node in nodes)


# --- bridge into the existing pipeline --------------------------------------

@pytest.mark.parametrize("prompt", [SWORD, ROBOT, SHIP, CASTLE, CHEST])
def test_blueprints_pass_existing_validation(prompt):
    specification = build_object(prompt)
    blueprint = blueprint_from_specification(
        specification, revision_id="rev_unit"
    )
    assert validate_blueprint(blueprint).valid
    names = [
        node.generated_object_names[0]
        for node in blueprint.component_graph.nodes
    ]
    assert len(names) == len(set(names))
    assert all(len(name) <= 63 for name in names)


def test_general_objects_only_expose_safe_animation_presets():
    for family in ObjectFamily:
        presets = supported_animation_presets(family)
        assert "turntable_360" in presets
        if family is not ObjectFamily.CREATURE:
            assert "creature_idle" not in presets


def test_measured_bounds_reflect_actual_placement():
    specification = build_object(SHIP)
    placements, _ = place_components(specification)
    width, depth, height = measure_bounds(placements)
    assert width > 0 and depth > 0 and height > 0
    assert width > height, "a spaceship should measure wider than it is tall"
