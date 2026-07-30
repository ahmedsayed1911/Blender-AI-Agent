from __future__ import annotations

import asyncio
import json

import pytest

from core.design_models import (
    CameraData,
    DesignPlan,
    DesignStep,
    LightData,
    MaterialAssignmentResult,
    MaterialData,
    ObjectMutationResult,
    TransformData,
    color,
    vector3,
)
from core.di import build_registry
from core.tools.design import SCHEMAS, build_design_tools
from design_runtime.executor import DesignExecutor
from design_runtime.planning import (
    PlanValidationError,
    parse_design_plan,
    is_affirmative_confirmation,
    validate_design_plan,
)


class FakeAdapter:
    def __init__(self):
        self.calls = []

    def _record(self, name, arguments, result):
        self.calls.append((name, arguments))
        return result

    def create_primitive(self, **arguments):
        return self._record(
            "create_primitive", arguments,
            ObjectMutationResult(arguments["name"], "MESH", TransformData.validated(
                arguments["location"], arguments["rotation_degrees"], arguments["scale"]
            )),
        )

    def transform_object(self, **arguments):
        return self._record(
            "transform_object", arguments,
            ObjectMutationResult(arguments["object_name"], "MESH", TransformData()),
        )

    def duplicate_object(self, **arguments):
        return self._record(
            "duplicate_object", arguments,
            ObjectMutationResult(arguments["new_name"], "MESH", TransformData()),
        )

    def rename_object(self, **arguments):
        return self._record(
            "rename_object", arguments,
            ObjectMutationResult(arguments["new_name"], "MESH", TransformData(),
                                 old_name=arguments["object_name"]),
        )

    def create_material(self, **arguments):
        return self._record(
            "create_material", arguments,
            MaterialData(arguments["name"], tuple(arguments["base_color"]),
                         arguments["roughness"], arguments["metallic"]),
        )

    def assign_material(self, **arguments):
        return self._record(
            "assign_material", arguments,
            MaterialAssignmentResult(arguments["object_name"], None,
                                     arguments["material_name"]),
        )

    def create_light(self, **arguments):
        return self._record(
            "create_light", arguments,
            LightData(arguments["name"], arguments["light_type"], TransformData(),
                      arguments["energy"], tuple(arguments["color"]),
                      arguments.get("size")),
        )

    def set_camera(self, **arguments):
        return self._record(
            "set_camera", arguments,
            CameraData(arguments["name"], TransformData(),
                       arguments["make_active"], True),
        )


VALID_ARGUMENTS = {
    "create_primitive": dict(primitive_type="cube", name="Floor",
                             location=[0, 0, 0], rotation_degrees=[0, 0, 0],
                             scale=[2, 2, 0.1]),
    "transform_object": dict(object_name="Floor", location=[0, 0, 1]),
    "duplicate_object": dict(source_object_name="Floor", new_name="FloorCopy"),
    "rename_object": dict(object_name="Floor", new_name="RoomFloor"),
    "create_material": dict(name="Wood", base_color=[.2, .1, .05, 1],
                            roughness=.4, metallic=0),
    "assign_material": dict(object_name="Floor", material_name="Wood"),
    "create_light": dict(name="KeyLight", light_type="AREA", location=[0, 0, 3],
                         rotation_degrees=[0, 0, 0], energy=500,
                         color=[1, .8, .6], size=3),
    "set_camera": dict(name="SceneCamera", location=[8, -10, 7],
                       rotation_degrees=[63, 0, 38], create_if_missing=True,
                       make_active=True),
}


@pytest.mark.parametrize("name", sorted(VALID_ARGUMENTS))
def test_each_mutation_tool_is_typed_and_has_safety_metadata(name):
    adapter = FakeAdapter()
    tool = {tool.name: tool for tool in build_design_tools(adapter)}[name]
    result = tool.execute(**VALID_ARGUMENTS[name])
    assert not isinstance(result, dict)
    assert tool.permission_level.value == "write"
    assert tool.metadata.mutates_scene is True
    assert tool.metadata.safe_to_parallelize is False
    assert tool.metadata.requires_confirmation is True
    assert tool.metadata.input_schema["additionalProperties"] is False
    assert adapter.calls[-1][0] == name


@pytest.mark.parametrize("bad", [[1, 2], [1, 2, 3, 4], [True, 2, 3],
                                  [float("nan"), 2, 3],
                                  [float("inf"), 2, 3]])
def test_vector_validation_rejects_invalid_values(bad):
    with pytest.raises(ValueError):
        vector3(bad, "vector")


@pytest.mark.parametrize("bad", [[-0.1, 0, 0, 1], [0, 0, 0, 1.1],
                                  [0, False, 0, 1]])
def test_color_validation_rejects_out_of_range_and_bool(bad):
    with pytest.raises(ValueError):
        color(bad)


def test_scale_is_strictly_positive_and_transform_requires_change():
    tools = {tool.name: tool for tool in build_design_tools(FakeAdapter())}
    bad = dict(VALID_ARGUMENTS["create_primitive"], scale=[1, 0, 1])
    with pytest.raises(ValueError):
        tools["create_primitive"].execute(**bad)
    with pytest.raises(ValueError):
        tools["transform_object"].execute(object_name="Floor")


def test_registry_discovers_all_phase1_tools_automatically():
    names = set(build_registry().names())
    assert set(SCHEMAS).issubset(names)
    assert "scene_info" in names
    assert "delete_object" not in names
    assert "execute_python" not in names


def _catalog():
    return [
        {
            "name": name,
            "inputSchema": schema,
            "metadata": {
                "permission_level": "write",
                "mutates_scene": True,
                "requires_confirmation": True,
            },
        }
        for name, schema in SCHEMAS.items()
    ]


def _plan_text(arguments=None, dependencies=None):
    return json.dumps({
        "plan_id": "room-1",
        "title": "Room",
        "steps": [{
            "step_id": "floor",
            "tool_name": "create_primitive",
            "arguments": arguments or {
                "primitive_type": "cube", "name": "Floor",
                "location": [0, 0, 0], "rotation_degrees": [0, 0, 0],
                "scale": [2, 2, .1],
            },
            "description": "Create floor",
            "dependencies": dependencies or [],
        }],
    })


def test_plan_json_parsing_and_validation():
    plan = parse_design_plan(_plan_text())
    assert validate_design_plan(plan, _catalog(), max_steps=10) is plan


def test_confirmation_decline_and_approval_are_explicit():
    assert is_affirmative_confirmation("y")
    assert is_affirmative_confirmation(" YES ")
    assert not is_affirmative_confirmation("")
    assert not is_affirmative_confirmation("true")
    assert not is_affirmative_confirmation("please")


def test_plan_rejects_unknown_tool_extra_missing_cycle_duplicate_and_limit():
    plan = parse_design_plan(_plan_text())
    plan.steps[0].tool_name = "delete_object"
    with pytest.raises(PlanValidationError, match="Unknown"):
        validate_design_plan(plan, _catalog(), max_steps=10)

    for arguments in (
        dict(VALID_ARGUMENTS["create_primitive"], surprise=True),
        {"name": "Floor"},
    ):
        plan = parse_design_plan(_plan_text(arguments))
        with pytest.raises(PlanValidationError, match="Invalid arguments"):
            validate_design_plan(plan, _catalog(), max_steps=10)

    first = DesignStep("a", "rename_object",
                       {"object_name": "One", "new_name": "Two"}, "a", ["b"])
    second = DesignStep("b", "rename_object",
                        {"object_name": "Two", "new_name": "One"}, "b", ["a"])
    with pytest.raises(PlanValidationError, match="cycle"):
        validate_design_plan(DesignPlan("cycle", "Cycle", [first, second]),
                             _catalog(), max_steps=10)
    with pytest.raises(PlanValidationError, match="Duplicate"):
        validate_design_plan(DesignPlan("dup", "Dup", [first, first]),
                             _catalog(), max_steps=10)
    with pytest.raises(PlanValidationError, match="maximum"):
        validate_design_plan(DesignPlan("limit", "Limit", [first]),
                             _catalog(), max_steps=0)


class FakeMCP:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []
        self.scene_calls = 0

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        if name == "scene_info":
            self.scene_calls += 1
            objects = [] if self.scene_calls == 1 else [{
                "name": "Floor", "type": "MESH", "location": [0, 0, 0],
                "rotation": [0, 0, 0], "scale": [2, 2, .1],
            }]
            return {"scene_name": "Scene", "objects": objects}
        if self.fail:
            raise RuntimeError("Blender failed")
        return {"name": arguments.get("name", "Floor")}


def test_executor_is_sequential_and_verifies_scene():
    mcp = FakeMCP()
    plan = parse_design_plan(_plan_text())
    result = asyncio.run(DesignExecutor(mcp).execute(plan))
    assert result.success
    assert result.steps[0].status == "completed"
    assert result.validation and result.validation.valid
    assert [name for name, _ in mcp.calls] == [
        "scene_info", "create_primitive", "scene_info"
    ]


def test_executor_stops_on_failure_and_reports_rollback_success_and_failure():
    async def rollback_success(plan, before):
        return True, ""

    plan = parse_design_plan(_plan_text())
    result = asyncio.run(
        DesignExecutor(FakeMCP(fail=True), rollback=rollback_success).execute(plan)
    )
    assert not result.success
    assert result.rollback_attempted and result.rollback_verified

    async def rollback_failure(plan, before):
        return False, "snapshot mismatch"

    plan = parse_design_plan(_plan_text())
    result = asyncio.run(
        DesignExecutor(FakeMCP(fail=True), rollback=rollback_failure).execute(plan)
    )
    assert not result.rollback_verified
    assert "snapshot mismatch" in result.error
