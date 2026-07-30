"""Tests for IBridge implementations and stubs."""

from __future__ import annotations

import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from core.bridge import (  # noqa: E402
    IBridge,
    LocalBridge,
    MCPBridge,
    NetworkBridge,
    SocketBridge,
)
from core.tools.compatibility import ToolDefinition  # noqa: E402
from core.tools.registry import ToolRegistry  # noqa: E402


class TestBridgeInterface(unittest.TestCase):
    def test_local_bridge_is_ibridge(self) -> None:
        reg = ToolRegistry(tools={})
        bridge = LocalBridge(registry=reg)
        self.assertIsInstance(bridge, IBridge)
        self.assertTrue(bridge.is_connected())

    def test_socket_bridge_reports_unavailable(self) -> None:
        bridge = SocketBridge(port=1, timeout=0.05)
        self.assertIsInstance(bridge, IBridge)
        self.assertFalse(bridge.is_connected())
        with self.assertRaises((ConnectionError, TimeoutError)):
            bridge.connect()
        result = bridge.call_tool("scene_info")
        self.assertFalse(result.success)
        self.assertIn("Blender unavailable", result.error or "")

    def test_mcp_bridge_not_implemented(self) -> None:
        bridge = MCPBridge()
        with self.assertRaises(NotImplementedError):
            bridge.connect()

    def test_network_bridge_not_implemented(self) -> None:
        bridge = NetworkBridge()
        with self.assertRaises(NotImplementedError):
            bridge.call_tool("scene_info")

    def test_bridges_are_swappable_type(self) -> None:
        """Callers type against IBridge; any impl can be injected."""

        def use_bridge(bridge: IBridge) -> bool:
            return bridge.is_connected()

        reg = ToolRegistry(
            tools={
                "ping": ToolDefinition(
                    name="ping",
                    description="ping",
                    handler=lambda **_: {"ok": True},
                )
            }
        )
        self.assertTrue(use_bridge(LocalBridge(registry=reg)))
        self.assertFalse(use_bridge(SocketBridge()))


if __name__ == "__main__":
    unittest.main()
