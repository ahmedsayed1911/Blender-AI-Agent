from dataclasses import fields

import pytest

from core.tools.geometry import build_geometry_tools
from generation_engine import (
    build_default_generator_registry, parse_generation_intent,
)
from geometry_engine import (
    build_geometry_specification, compile_geometry_plan,
    validate_geometry_plan, validate_skeleton,
)
from geometry_engine.models import (
    GeometryPlan, ProfileType, RefinementLevel, SkeletonEdge, SkeletonGraph,
    SkeletonNode,
)
from geometry_engine.repair import repairs_for_issues


LAMP = "Create a modern adjustable desk lamp with connected arms and shade."
CREATURE = "Create a dark-fantasy quadruped creature with horns and a tail."
DRAGON = "Create a dark fantasy dragon with wings, horns, and a long tail."
SPIDER = "Create a giant spider with mandibles and many legs."


@pytest.mark.parametrize("prompt", [LAMP, CREATURE])
def test_specification_and_plan_are_deterministic_and_owned(prompt):
    blueprint = build_default_generator_registry().build_blueprint(
        parse_generation_intent(prompt)
    )
    spec = build_geometry_specification(blueprint, "presentation")
    plan = compile_geometry_plan(
        spec, blueprint, plan_id=blueprint.blueprint_id,
        job_id="job_test", revision_id="rev_test",
    )
    assert validate_skeleton(spec.skeleton).valid
    assert validate_geometry_plan(plan).valid
    assert plan.refinement_level is RefinementLevel.PRESENTATION
    assert all(operation.arguments["job_id"] == "job_test"
               and operation.arguments["revision_id"] == "rev_test"
               for operation in plan.operations)
    assert {operation.tool_name for operation in plan.operations} <= {
        "create_profiled_segment", "create_polyline_tube",
        "create_lathed_profile",
    }


@pytest.mark.parametrize("prompt", [DRAGON, SPIDER])
def test_new_anatomy_component_types_compile_within_limits(prompt):
    blueprint = build_default_generator_registry().build_blueprint(
        parse_generation_intent(prompt)
    )
    spec = build_geometry_specification(blueprint, "refined")
    plan = compile_geometry_plan(
        spec, blueprint, plan_id=blueprint.blueprint_id,
        job_id="job_test", revision_id="rev_test",
    )
    assert validate_skeleton(spec.skeleton).valid
    assert validate_geometry_plan(plan).valid
    assert {operation.tool_name for operation in plan.operations} <= {
        "create_profiled_segment", "create_polyline_tube",
        "create_lathed_profile",
    }
    component_types = {
        node.component_type for node in blueprint.component_graph.nodes
    }
    assert component_types & {
        "wing_shoulder", "wing_membrane", "mandible", "arm",
    }


def test_invalid_skeleton_reference_and_cycle_rejected():
    node = SkeletonNode("root", "root", (0, 0, 0), 1)
    missing = SkeletonGraph(
        (node,), (SkeletonEdge("edge", "root", "missing", "bad", 1, 1),),
        ("root",),
    )
    assert not validate_skeleton(missing).valid
    cyclic = SkeletonGraph(
        (node, SkeletonNode("child", "child", (1, 0, 0), 1)),
        (SkeletonEdge("a", "root", "child", "link", 1, 1),
         SkeletonEdge("b", "child", "root", "link", 1, 1)),
        ("root",),
    )
    assert not validate_skeleton(cyclic).valid


def test_profile_allowlist_and_geometry_tool_safety_metadata():
    assert {item.value for item in ProfileType} == {
        "circular", "elliptical", "rounded_rectangular",
        "tapered_rectangular", "truncated_conical",
    }
    tools = build_geometry_tools()
    assert len(tools) == 3
    assert all(tool.metadata.mutates_scene and tool.metadata.requires_confirmation
               and not tool.metadata.safe_to_parallelize
               and tool.metadata.input_schema["additionalProperties"] is False
               for tool in tools)


def test_geometry_input_limits_reject_invalid_paths_and_lathe_profiles():
    tools = {tool.metadata.name: tool for tool in build_geometry_tools()}
    ownership = dict(plan_id="plan", job_id="job", revision_id="revision",
                     component_id="component", semantic_role="role")
    with pytest.raises(ValueError, match="equal lengths"):
        tools["create_polyline_tube"].execute(
            **ownership, name="Tube", points=[[0, 0, 0], [1, 0, 0]],
            radii=[.1], profile="circular", sides=8, capped=True,
            smooth=True, material_role="metal",
        )
    with pytest.raises(ValueError, match="strictly increasing"):
        tools["create_lathed_profile"].execute(
            **ownership, name="Base",
            profile_points=[[0, 0], [1, 1], [.5, .5]], axis="Z",
            segments=16, capped=True, smooth=True, location=[0, 0, 0],
            rotation_degrees=[0, 0, 0], material_role="metal",
        )


def test_complexity_limits_fail_before_mutation():
    plan = GeometryPlan("plan", RefinementLevel.REFINED, (), 999, 999)
    result = validate_geometry_plan(
        plan, max_total_vertices=100, max_total_faces=100
    )
    assert not result.valid
    assert len(result.errors) == 2


def test_repair_mapping_is_bounded_and_allowlisted():
    repairs = repairs_for_issues([
        ("neck", "disconnected_neck"), ("jaw", "detached_jaw"),
        ("user", "delete_everything"),
    ])
    assert [item.action for item in repairs] == [
        "increase_attachment_overlap", "align_child_anchor",
    ]


def test_compatibility_models_do_not_duplicate_ownership_fields():
    names = {item.name for item in fields(SkeletonNode)}
    assert "node_id" in names and "parent_id" in names
