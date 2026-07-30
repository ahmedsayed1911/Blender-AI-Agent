"""Tests for MCP tool service without a live server."""

from __future__ import annotations

import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from mcp_server.tools import MCPToolService  # noqa: E402


class _FakeBackend:
    """Minimal BlenderBackend stand-in."""

    def scene_info(self):
        return {
            "scene_name": "Scene",
            "objects": [],
        }


class TestMCPToolService(unittest.TestCase):
    """MCPToolService unit tests."""

    def test_no_backend_raises(self) -> None:
        service = MCPToolService(backend=None)
        with self.assertRaises(RuntimeError):
            service.call_scene_info()

    def test_with_backend(self) -> None:
        service = MCPToolService(backend=_FakeBackend())
        result = service.call_scene_info()
        self.assertEqual(result["scene_name"], "Scene")
        self.assertEqual(result["objects"], [])

    def test_call_alias(self) -> None:
        service = MCPToolService(backend=_FakeBackend())
        result = service.call("get_scene_info")
        self.assertEqual(result["scene_name"], "Scene")

    def test_unknown_tool(self) -> None:
        service = MCPToolService(backend=_FakeBackend())
        with self.assertRaises(KeyError):
            service.call("delete_universe")


if __name__ == "__main__":
    unittest.main()
