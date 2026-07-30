"""Tests for Tool ABC, categories, metadata, and SceneInfoTool."""

from __future__ import annotations

import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from core.categories import ToolCategory, all_categories  # noqa: E402
from core.models import SceneInfoData  # noqa: E402
from core.tools.base import PermissionLevel, Tool  # noqa: E402
from core.tools.registry import ToolRegistry, list_tools  # noqa: E402
from core.tools.scene_info import SceneInfoTool  # noqa: E402


class TestCategories(unittest.TestCase):
    def test_all_required_categories_exist(self) -> None:
        values = {c.value for c in all_categories()}
        required = {
            "scene",
            "objects",
            "mesh",
            "materials",
            "animation",
            "lighting",
            "camera",
            "rendering",
            "geometry_nodes",
            "sculpt",
            "utilities",
        }
        self.assertTrue(required.issubset(values))
        self.assertEqual(ToolCategory.SCENE.display_name, "Scene")
        self.assertEqual(ToolCategory.GEOMETRY_NODES.display_name, "Geometry Nodes")


class TestSceneInfoTool(unittest.TestCase):
    def test_is_tool_subclass(self) -> None:
        self.assertTrue(issubclass(SceneInfoTool, Tool))

    def test_metadata_contract(self) -> None:
        tool = SceneInfoTool(scene_collector=lambda: SceneInfoData("S", []))
        meta = tool.metadata
        self.assertEqual(tool.name, "scene_info")
        self.assertEqual(tool.category, ToolCategory.SCENE)
        self.assertEqual(tool.permission_level, PermissionLevel.READ)
        self.assertFalse(meta.mutates_scene)
        self.assertTrue(meta.safe_to_parallelize)
        self.assertFalse(meta.requires_confirmation)
        self.assertTrue(meta.llm_description)
        self.assertTrue(meta.human_description)
        self.assertIn("type", meta.input_schema)
        self.assertIn("properties", meta.output_schema)
        self.assertGreaterEqual(len(meta.examples), 1)
        self.assertTrue(meta.tags)
        self.assertTrue(meta.keywords)

    def test_execute_returns_typed_model(self) -> None:
        expected = SceneInfoData(scene_name="Scene", objects=[])
        tool = SceneInfoTool(scene_collector=lambda scene=None: expected)
        result = tool.execute()
        self.assertIs(type(result), SceneInfoData)
        self.assertEqual(result.scene_name, "Scene")

    def test_execute_without_collector_raises(self) -> None:
        tool = SceneInfoTool()
        with self.assertRaises(RuntimeError):
            tool.execute()

    def test_discovery_via_list_tools(self) -> None:
        tool = SceneInfoTool(scene_collector=lambda: SceneInfoData("S", []))
        registry = ToolRegistry(tools={})
        registry.register(tool, aliases=("get_scene_info",))
        descriptors = list_tools(registry)
        self.assertEqual(len(descriptors), 1)
        d = descriptors[0]
        self.assertEqual(d.name, "scene_info")
        self.assertEqual(d.category, "scene")
        self.assertEqual(d.version, "1.0.0")
        self.assertIsInstance(d.parameters, dict)
        self.assertIsInstance(d.output_schema, dict)
        self.assertIsInstance(d.examples, list)
        self.assertEqual(d.permission_level, "read")


if __name__ == "__main__":
    unittest.main()
