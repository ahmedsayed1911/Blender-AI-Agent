"""Architecture boundary compliance tests (normal Python, no bpy required)."""

from __future__ import annotations

import inspect
import unittest
from typing import get_type_hints
from unittest.mock import patch

import core.bridge.local as local_bridge_module
import core.tools.registry as registry_module
import core.tools.scene_info as scene_tool_module
from blender_addon import scene as scene_module
from core.bridge.base import BridgeResult
from core.bridge.local import LocalBridge
from core.models import SceneInfo, SceneInfoData, ToolResult
from core.tools.registry import ToolRegistry
from core.tools.scene_info import SceneInfoTool
from mcp_server.serialization import serialize_mcp_result


class TestArchitectureCompliance(unittest.TestCase):
    def setUp(self) -> None:
        self.scene = SceneInfoData(scene_name="Scene", objects=[])

    def test_exact_canonical_runtime_type_and_alias(self) -> None:
        self.assertIs(SceneInfo, SceneInfoData)
        self.assertIs(type(self.scene), SceneInfoData)
        self.assertEqual(
            f"{type(self.scene).__module__}.{type(self.scene).__name__}",
            "core.models.SceneInfoData",
        )

    def test_scene_service_returns_canonical_type(self) -> None:
        with patch.object(
            scene_module, "collect_scene_info", return_value=self.scene
        ):
            self.assertIs(type(scene_module.scene_info()), SceneInfoData)
            self.assertEqual(
                scene_module.scene_info_dict(),
                {"scene_name": "Scene", "objects": []},
            )

    def test_tool_and_local_bridge_keep_typed_result(self) -> None:
        tool = SceneInfoTool(scene_collector=lambda: self.scene)
        self.assertIs(type(tool.execute()), SceneInfoData)
        registry = ToolRegistry(tools={})
        registry.register(tool)
        result = LocalBridge(registry=registry).execute_tool("scene_info")
        self.assertTrue(result.success)
        self.assertIs(type(result.data), SceneInfoData)

    def test_typed_api_annotations(self) -> None:
        tool_hints = get_type_hints(SceneInfoTool.execute)
        bridge_hints = get_type_hints(LocalBridge.get_scene_info)
        self.assertIs(tool_hints["return"], SceneInfoData)
        self.assertEqual(
            bridge_hints["return"],
            BridgeResult[SceneInfoData],
        )

    def test_mcp_adapter_serializes_typed_result(self) -> None:
        payload = serialize_mcp_result(self.scene)
        self.assertIs(type(payload), dict)
        self.assertEqual(payload, {"scene_name": "Scene", "objects": []})
        envelope = ToolResult.ok("scene_info", data=self.scene)
        serialized_envelope = serialize_mcp_result(envelope)
        self.assertEqual(
            serialized_envelope["data"],
            {"scene_name": "Scene", "objects": []},
        )

    def test_execution_layers_do_not_import_serialization(self) -> None:
        for module in (
            scene_tool_module,
            registry_module,
            local_bridge_module,
        ):
            source = inspect.getsource(module)
            self.assertNotIn("core.serialization", source)
            self.assertNotIn("to_json_", source)
            self.assertNotIn("json.dumps", source)


if __name__ == "__main__":
    unittest.main()
