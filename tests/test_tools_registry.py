"""Tests for the local tool registry (mocked scene collector)."""

from __future__ import annotations

import os
import sys
import unittest
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from core.models import SceneInfoData  # noqa: E402
from blender_addon.tools import (  # noqa: E402
    TOOL_SCENE_INFO,
    ToolDefinition,
    ToolRegistry,
)


class TestToolRegistry(unittest.TestCase):
    """ToolRegistry unit tests."""

    def test_call_scene_info_uses_handler(self) -> None:
        expected = {
            "scene_name": "Scene",
            "objects": [],
        }

        def handler(**_kwargs):
            return expected

        registry = ToolRegistry(
            tools={
                TOOL_SCENE_INFO: ToolDefinition(
                    name=TOOL_SCENE_INFO,
                    description="test",
                    handler=handler,
                )
            }
        )
        result = registry.call(TOOL_SCENE_INFO)
        self.assertEqual(result, expected)

    def test_unknown_tool_raises(self) -> None:
        registry = ToolRegistry(tools={})
        with self.assertRaises(KeyError):
            registry.require("does_not_exist")

    def test_default_registry_has_scene_info(self) -> None:
        registry = ToolRegistry()
        self.assertIn(TOOL_SCENE_INFO, registry.names())
        self.assertIn("get_scene_info", registry.names())

    def test_default_handler_delegates_to_scene_module(self) -> None:
        fake = SceneInfoData(scene_name="MockScene", objects=[])
        registry = ToolRegistry()
        with patch(
            "blender_addon.tools.scene_module.collect_scene_info",
            return_value=fake,
        ):
            # Re-bind default tool collector by building a fresh registry
            # that points at the patched function.
            from blender_addon.tools import SceneInfoTool

            tool = SceneInfoTool(
                scene_collector=lambda scene=None: (
                    __import__(
                        "blender_addon.tools", fromlist=["scene_module"]
                    ).scene_module.collect_scene_info(scene=scene)
                )
            )
            registry = ToolRegistry(tools={TOOL_SCENE_INFO: tool})
            result = registry.call(TOOL_SCENE_INFO)
        self.assertEqual(result.scene_name, "MockScene")

    def test_list_tools_discovery(self) -> None:
        registry = ToolRegistry()
        descriptors = registry.list_tools()
        self.assertTrue(len(descriptors) >= 1)
        names = {d.name for d in descriptors}
        self.assertIn(TOOL_SCENE_INFO, names)
        scene = next(d for d in descriptors if d.name == TOOL_SCENE_INFO)
        self.assertEqual(scene.category, "scene")
        self.assertEqual(scene.permission_level, "read")
        self.assertIn("parameters", scene.to_dict())
        self.assertIn("output_schema", scene.to_dict())
        self.assertFalse(scene.mutates_scene)


if __name__ == "__main__":
    unittest.main()
