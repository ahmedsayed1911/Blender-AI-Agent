from __future__ import annotations

import asyncio
from pathlib import Path
import struct

import pytest

from core.design_models import DesignPlan, DesignStep
from core.di import build_registry
from core.tools.visual import VISUAL_SCHEMAS, build_visual_tools
from core.visual_models import (
    CameraAimResult,
    CameraFramingData,
    CollectionData,
    CollectionMoveResult,
    ModifierResult,
    RenderConfigurationResult,
    RenderPreviewResult,
    RenderSettingsData,
    ShadingResult,
)
from design_runtime.executor import DesignExecutor
from design_runtime.planning import concise_plan, validate_design_plan
from mcp_client.client import MCPClient


SETTINGS = RenderSettingsData(
    "BLENDER_EEVEE_NEXT", 512, 512, 100, 32, False, "PNG"
)


class FakeVisualAdapter:
    def __init__(self):
        self.calls = []
        self.objects = {"Mesh": "MESH", "Camera": "CAMERA", "Light": "LIGHT"}
        self.collections = {"Collection"}
        self.memberships = {"Mesh": ["Collection"]}

    def add_bevel_modifier(self, **kwargs):
        self.calls.append(("add_bevel_modifier", kwargs))
        if self.objects.get(kwargs["object_name"]) != "MESH":
            raise ValueError("unsupported object")
        return ModifierResult(kwargs["object_name"], kwargs["modifier_name"],
                              "BEVEL", kwargs["width"], kwargs["segments"],
                              kwargs["limit_method"], kwargs["angle_degrees"])

    def set_smooth_shading(self, **kwargs):
        self.calls.append(("set_smooth_shading", kwargs))
        return ShadingResult(kwargs["object_name"], False, kwargs["smooth"], 6)

    def create_collection(self, **kwargs):
        if kwargs["name"] in self.collections:
            raise ValueError("duplicate collection")
        self.collections.add(kwargs["name"])
        return CollectionData(kwargs["name"], kwargs["parent_collection"])

    def move_to_collection(self, **kwargs):
        previous = tuple(self.memberships[kwargs["object_name"]])
        if kwargs["unlink_from_other_collections"]:
            self.memberships[kwargs["object_name"]] = [kwargs["collection_name"]]
        elif kwargs["collection_name"] not in self.memberships[kwargs["object_name"]]:
            self.memberships[kwargs["object_name"]].append(kwargs["collection_name"])
        return CollectionMoveResult(
            kwargs["object_name"], previous,
            tuple(self.memberships[kwargs["object_name"]]),
        )

    def aim_camera_at(self, **kwargs):
        if kwargs["target_location"] == [0, 0, 0]:
            raise ValueError("zero distance")
        return CameraAimResult(kwargs["camera_name"], (0, 0, 1), (0, 0, 0),
                               (90, 0, 0), kwargs["roll_degrees"])

    def configure_render(self, **kwargs):
        current = RenderSettingsData(
            kwargs["engine"], kwargs["resolution_x"], kwargs["resolution_y"],
            kwargs["resolution_percentage"], kwargs["samples"],
            kwargs["transparent_background"], kwargs["file_format"],
        )
        return RenderConfigurationResult(SETTINGS, current)

    def render_preview(self, **kwargs):
        if "camera" not in self.objects:
            raise ValueError("missing active camera")
        return RenderPreviewResult(True, "artifacts/previews/test.png",
                                   (512, 512), "BLENDER_EEVEE_NEXT", .1, 100)

    def frame_camera_on_objects(self, **kwargs):
        return CameraFramingData(
            kwargs["camera_name"], tuple(kwargs["object_names"]), (-1, -1, -1),
            (1, 1, 1), (0, 0, 0), (0, 0, 0), (0, 0, 0),
            (0, 5, 2), (70, 0, 180), (0, -1, -.3), 5, kwargs["margin"],
            45, .1, 100, tuple(kwargs["object_names"]),
        )


VALID = {
    "add_bevel_modifier": {
        "object_name": "Mesh", "width": .08, "segments": 3,
        "limit_method": "ANGLE", "angle_degrees": 30,
        "modifier_name": "AI_Bevel",
    },
    "set_smooth_shading": {"object_name": "Mesh", "smooth": True},
    "create_collection": {"name": "Furniture", "parent_collection": None},
    "move_to_collection": {
        "object_name": "Mesh", "collection_name": "Furniture",
        "unlink_from_other_collections": False,
    },
    "aim_camera_at": {
        "camera_name": "Camera", "target_object_name": "Mesh",
        "target_location": None, "roll_degrees": 0,
    },
    "frame_camera_on_objects": {
        "camera_name": "Camera", "object_names": ["Mesh"], "margin": 1.15,
        "view_direction": [0, -1, -.35],
    },
    "configure_render": {
        "engine": "BLENDER_EEVEE_NEXT", "resolution_x": 512,
        "resolution_y": 512, "resolution_percentage": 100, "samples": 32,
        "transparent_background": False, "file_format": "PNG",
    },
    "render_preview": {
        "output_name": "modern_room", "overwrite": True,
        "diagnostic_mode": False,
    },
}


@pytest.mark.parametrize("name", sorted(VALID))
def test_visual_tools_are_typed_and_confirmed(name):
    adapter = FakeVisualAdapter()
    if name == "move_to_collection":
        adapter.collections.add("Furniture")
    if name == "render_preview":
        adapter.objects["camera"] = "CAMERA"
    tool = {tool.name: tool for tool in build_visual_tools(adapter)}[name]
    result = tool.execute(**VALID[name])
    assert not isinstance(result, dict)
    assert tool.metadata.permission_level.value == "write"
    assert tool.metadata.mutates_scene
    assert tool.metadata.requires_confirmation
    assert not tool.metadata.safe_to_parallelize
    assert tool.input_schema["additionalProperties"] is False


def test_bevel_limits_and_unsupported_object():
    tools = {tool.name: tool for tool in build_visual_tools(
        FakeVisualAdapter(), bevel_max_width=.5, bevel_max_segments=4
    )}
    for changes in ({"width": 0}, {"width": .6}, {"segments": 5},
                    {"segments": True}, {"angle_degrees": 181},
                    {"limit_method": "WEIGHT"}):
        arguments = dict(VALID["add_bevel_modifier"], **changes)
        with pytest.raises(ValueError):
            tools["add_bevel_modifier"].execute(**arguments)
    arguments = dict(VALID["add_bevel_modifier"], object_name="Light")
    with pytest.raises(ValueError, match="unsupported"):
        tools["add_bevel_modifier"].execute(**arguments)


def test_collection_duplicate_and_membership_policy():
    adapter = FakeVisualAdapter()
    tools = {tool.name: tool for tool in build_visual_tools(adapter)}
    with pytest.raises(ValueError, match="duplicate"):
        tools["create_collection"].execute(name="Collection", parent_collection=None)
    adapter.collections.add("Furniture")
    first = tools["move_to_collection"].execute(**VALID["move_to_collection"])
    second = tools["move_to_collection"].execute(**VALID["move_to_collection"])
    assert first.new_collections == second.new_collections
    moved = tools["move_to_collection"].execute(
        object_name="Mesh", collection_name="Furniture",
        unlink_from_other_collections=True,
    )
    assert moved.new_collections == ("Furniture",)


def test_camera_target_modes_and_zero_distance():
    tool = {tool.name: tool for tool in build_visual_tools(FakeVisualAdapter())}[
        "aim_camera_at"
    ]
    for object_target, location_target in ((None, None), ("Mesh", [0, 0, 1])):
        args = dict(VALID["aim_camera_at"],
                    target_object_name=object_target,
                    target_location=location_target)
        with pytest.raises(ValueError, match="Exactly one"):
            tool.execute(**args)
    args = dict(VALID["aim_camera_at"], target_object_name=None,
                target_location=[0, 0, 0])
    with pytest.raises(ValueError, match="zero"):
        tool.execute(**args)


def test_render_allowlists_limits_and_safe_output_name():
    tools = {tool.name: tool for tool in build_visual_tools(
        FakeVisualAdapter(), render_max_width=1024,
        render_max_height=1024, render_max_samples=64
    )}
    for changes in (
        {"engine": "CYCLES"}, {"file_format": "JPEG"},
        {"resolution_x": 2048}, {"resolution_y": 32}, {"samples": 65},
        {"samples": True},
    ):
        args = dict(VALID["configure_render"], **changes)
        with pytest.raises(ValueError):
            tools["configure_render"].execute(**args)
    for name in ("../escape", "..\\escape", "C:\\escape", "/absolute", "bad.png"):
        with pytest.raises(ValueError):
            tools["render_preview"].execute(
                output_name=name, overwrite=True, diagnostic_mode=False
            )


def test_plan_accepts_visual_tools_and_display_groups():
    registry = build_registry()
    catalog = [
        {
            "name": descriptor.name,
            "inputSchema": descriptor.parameters,
            "metadata": {
                "permission_level": descriptor.permission_level,
                "mutates_scene": descriptor.mutates_scene,
                "requires_confirmation": descriptor.requires_confirmation,
            },
        }
        for descriptor in registry.list_tools()
    ]
    steps = [
        DesignStep("bevel", "add_bevel_modifier", VALID["add_bevel_modifier"],
                   "Bevel table"),
        DesignStep("render-config", "configure_render", VALID["configure_render"],
                   "Configure Eevee", ["bevel"]),
        DesignStep("render", "render_preview", VALID["render_preview"],
                   "Render PNG", ["render-config"]),
    ]
    plan = DesignPlan("visual", "Visual", steps)
    validate_design_plan(plan, catalog, max_steps=10)
    display = concise_plan(plan)
    assert "Scene mutations:" in display
    assert "Render configuration:" in display
    assert "File output:" in display


def test_verifier_accepts_camera_transform_changed_by_framing():
    class SceneClient:
        def __init__(self):
            self.calls = 0

        async def call_tool(self, name, arguments):
            self.calls += 1
            objects = [] if self.calls == 1 else [{
                "name": "SceneCamera", "type": "CAMERA",
                "location": [10, -12, 7], "rotation": [1.1, 0, .4],
                "scale": [1, 1, 1],
            }]
            return {"scene_name": "Scene", "objects": objects}

    plan = DesignPlan("camera", "Camera", [
        DesignStep("set", "set_camera", {
            "name": "SceneCamera", "location": [0, -10, 6],
            "rotation_degrees": [60, 0, 0], "create_if_missing": True,
            "make_active": True,
        }, "Set", []),
        DesignStep("frame", "frame_camera_on_objects", {
            "camera_name": "SceneCamera", "object_names": ["Subject"],
            "margin": 1.15, "view_direction": [0.3, 1, -.35],
        }, "Frame", ["set"]),
    ])
    client = SceneClient()
    executor = DesignExecutor(client)
    async def check():
        before = await executor._call("scene_info", {})
        return await executor.verify(plan, before)
    result = asyncio.run(check())
    assert result.valid


def test_render_failure_preserves_scene_and_reports_distinct_status():
    class FailingMCP:
        async def call_tool(self, name, arguments):
            if name == "scene_info":
                return {"scene_name": "Scene", "objects": []}
            raise RuntimeError("render failed")

    step = DesignStep("render", "render_preview", VALID["render_preview"],
                      "Render", [])
    result = asyncio.run(DesignExecutor(FailingMCP()).execute(
        DesignPlan("render-fail", "Render", [step])
    ))
    assert result.final_status == "RENDER_FAILED"
    assert not result.rollback_attempted


def test_render_timeout_is_structured_as_render_failure():
    class SlowMCP:
        async def call_tool(self, name, arguments):
            if name == "scene_info":
                return {"scene_name": "Scene", "objects": []}
            await asyncio.sleep(.05)
            return {}

    step = DesignStep("render", "render_preview", VALID["render_preview"],
                      "Render", [])
    result = asyncio.run(DesignExecutor(
        SlowMCP(), per_tool_timeout=.001
    ).execute(DesignPlan("timeout", "Timeout", [step])))
    assert result.final_status == "RENDER_FAILED"
    assert "TimeoutError" in (result.error or "")


def test_render_integrity_rejects_empty_png():
    output = Path("artifacts") / "test_empty_preview.png"
    output.parent.mkdir(exist_ok=True)
    try:
        output.write_bytes(b"")
        step = DesignStep("render", "render_preview", {}, "Render", [])
        step.result = {
            "output_path": str(output), "resolution": [64, 64],
        }
        plan = DesignPlan("render", "Render", [step])
        result = DesignExecutor.validate_render(
            plan,
            __import__("core.design_models", fromlist=["DesignValidationResult"])
            .DesignValidationResult(True, ()),
        )
        assert result and not result.valid
    finally:
        output.unlink(missing_ok=True)


def test_tool_discovery_is_cached():
    class Session:
        def __init__(self):
            self.calls = 0

        async def list_tools(self):
            self.calls += 1
            return type("Result", (), {"tools": []})()

    client = MCPClient()
    client.session = Session()
    asyncio.run(client.list_tools())
    asyncio.run(client.list_tools())
    assert client.session.calls == 1
