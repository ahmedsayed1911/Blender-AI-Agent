"""Tests for DI container and automatic MCP registration helpers."""

from __future__ import annotations

import os
import sys
import unittest
from typing import Any, List

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from core.bridge.local import LocalBridge  # noqa: E402
from core.di import (  # noqa: E402
    build_container,
    build_registry,
    get_container,
    reset_container,
    set_container,
)
from core.mcp_registration import (  # noqa: E402
    build_mcp_tool_table,
    make_bridge_handler,
    register_tools_with_fastmcp,
)
from core.models import SceneInfoData  # noqa: E402
from core.tools.scene_info import SceneInfoTool  # noqa: E402


class _FakeFastMCP:
    """Minimal FastMCP stand-in capturing tool registrations."""

    def __init__(self) -> None:
        self.registered: List[dict] = []

    def tool(self, name: str, description: str, **metadata):  # type: ignore[no-untyped-def]
        def decorator(fn):  # type: ignore[no-untyped-def]
            self.registered.append(
                {
                    "name": name,
                    "description": description,
                    "metadata": metadata,
                    "fn": fn,
                }
            )
            return fn

        return decorator


class TestDI(unittest.TestCase):
    def tearDown(self) -> None:
        reset_container()

    def test_build_container_with_collector(self) -> None:
        collector = lambda scene=None: SceneInfoData(scene_name="DI", objects=[])
        container = build_container(scene_collector=collector)
        result = container.bridge.call_tool("scene_info")
        self.assertTrue(result.success)
        self.assertIs(type(result.data), SceneInfoData)
        self.assertEqual(result.data.scene_name, "DI")

    def test_set_and_get_container(self) -> None:
        reset_container()
        custom = build_container(
            scene_collector=lambda: SceneInfoData("X", []),
        )
        set_container(custom)
        self.assertIs(get_container(), custom)

    def test_build_registry_registers_scene_info(self) -> None:
        reg = build_registry(scene_collector=lambda: SceneInfoData("R", []))
        self.assertIn("scene_info", reg.names())
        self.assertIn("get_scene_info", reg.names())


class TestMCPRegistration(unittest.TestCase):
    def test_auto_register_from_registry(self) -> None:
        tool = SceneInfoTool(scene_collector=lambda: SceneInfoData("S", []))
        from core.tools.registry import ToolRegistry

        registry = ToolRegistry(tools={})
        registry.register(tool)
        bridge = LocalBridge(registry=registry)
        app = _FakeFastMCP()
        names = register_tools_with_fastmcp(app, registry, bridge)
        self.assertEqual(names, ["scene_info"])
        self.assertEqual(len(app.registered), 1)
        self.assertEqual(app.registered[0]["name"], "scene_info")
        # Invoke auto handler
        payload = app.registered[0]["fn"]()
        self.assertEqual(payload["scene_name"], "S")

    def test_build_mcp_tool_table(self) -> None:
        from core.tools.registry import ToolRegistry

        registry = ToolRegistry(tools={})
        registry.register(SceneInfoTool())
        table = build_mcp_tool_table(registry)
        self.assertEqual(table[0]["name"], "scene_info")
        self.assertEqual(table[0]["category"], "scene")

    def test_make_bridge_handler_error(self) -> None:
        from core.tools.registry import ToolRegistry

        bridge = LocalBridge(registry=ToolRegistry(tools={}))
        handler = make_bridge_handler(bridge, "missing")
        with self.assertRaises(RuntimeError):
            handler()


if __name__ == "__main__":
    unittest.main()
