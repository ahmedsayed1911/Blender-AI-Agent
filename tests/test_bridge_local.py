"""Tests for the local (in-process) bridge."""

from __future__ import annotations

import json
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from blender_addon.bridge import LocalBridge  # noqa: E402
from blender_addon.tools import TOOL_SCENE_INFO, ToolDefinition, ToolRegistry  # noqa: E402
from core.models import ObjectInfo, SceneInfoData  # noqa: E402


class TestLocalBridge(unittest.TestCase):
    """LocalBridge unit tests."""

    def test_get_scene_info_success(self) -> None:
        payload = {
            "scene_name": "Scene",
            "objects": [
                {
                    "name": "Cube",
                    "type": "MESH",
                    "location": [0, 0, 0],
                    "rotation": [0, 0, 0],
                    "scale": [1, 1, 1],
                    "selected": False,
                    "collection": "Collection",
                    "visibility": True,
                }
            ],
        }
        registry = ToolRegistry(
            tools={
                TOOL_SCENE_INFO: ToolDefinition(
                    name=TOOL_SCENE_INFO,
                    description="test",
                    handler=lambda **_: payload,
                )
            }
        )
        bridge = LocalBridge(registry=registry)
        result = bridge.get_scene_info()
        self.assertTrue(result.success)
        self.assertEqual(result.data["scene_name"], "Scene")
        formatted = bridge.format_scene_info_json()
        parsed = json.loads(formatted)
        self.assertEqual(parsed["objects"][0]["name"], "Cube")

    def test_serializes_typed_scene_info(self) -> None:
        scene = SceneInfoData(
            scene_name="Scene",
            objects=[
                ObjectInfo(
                    name="Cube",
                    type="MESH",
                    location=(0.0, 0.0, 0.0),
                    rotation=(0.0, 0.0, 0.0),
                    scale=(1.0, 1.0, 1.0),
                    selected=False,
                    collection="Collection",
                    visibility=True,
                )
            ],
        )
        registry = ToolRegistry(
            tools={
                TOOL_SCENE_INFO: ToolDefinition(
                    name=TOOL_SCENE_INFO,
                    description="test",
                    handler=lambda **_: scene,
                )
            }
        )
        bridge = LocalBridge(registry=registry)
        result = bridge.get_scene_info()
        self.assertTrue(result.success)
        self.assertIs(type(result.data), SceneInfoData)
        self.assertEqual(result.data.objects[0].location, (0.0, 0.0, 0.0))

    def test_unknown_tool_failure(self) -> None:
        bridge = LocalBridge(registry=ToolRegistry(tools={}))
        result = bridge.call_tool("missing")
        self.assertFalse(result.success)
        self.assertIsNotNone(result.error)

    def test_handler_exception_is_captured(self) -> None:
        def boom(**_kwargs):
            raise RuntimeError("simulated failure")

        registry = ToolRegistry(
            tools={
                TOOL_SCENE_INFO: ToolDefinition(
                    name=TOOL_SCENE_INFO,
                    description="test",
                    handler=boom,
                )
            }
        )
        bridge = LocalBridge(registry=registry)
        result = bridge.get_scene_info()
        self.assertFalse(result.success)
        self.assertIn("simulated failure", result.error or "")


if __name__ == "__main__":
    unittest.main()
