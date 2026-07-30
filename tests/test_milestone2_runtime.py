"""Milestone 2 runtime tests with no live Blender/Ollama requirements."""

from __future__ import annotations

import json
import unittest

import httpx

from core.bridge.local import LocalBridge
from core.bridge.socket_bridge import SocketBridge
from core.config import RuntimeConfig
from core.models import SceneInfoData
from core.design_models import ObjectMutationResult, TransformData
from core.di import build_registry
from core.tools.registry import ToolRegistry
from core.tools.scene_info import SceneInfoTool
from mcp_client.client import MCPClient, MCPClientError
from mcp_server.server import _build_app
from ollama_adapter.client import OllamaAdapter, OllamaError


def _registry() -> ToolRegistry:
    registry = ToolRegistry(tools={})
    registry.register(
        SceneInfoTool(lambda: SceneInfoData(scene_name="Scene", objects=[]))
    )
    return registry


class TestFastMCPRuntime(unittest.IsolatedAsyncioTestCase):
    async def test_server_auto_exposes_and_calls_registry_tool(self) -> None:
        registry = _registry()
        app = _build_app(bridge=LocalBridge(registry), registry=registry)
        tools = await app.list_tools()
        self.assertEqual([tool.name for tool in tools], ["scene_info"])
        self.assertEqual(tools[0].inputSchema["properties"], {})
        self.assertIn("active Blender scene", tools[0].description)
        self.assertEqual(tools[0].meta["category"], "scene")
        self.assertFalse(tools[0].meta["mutates_scene"])
        result = await app.call_tool("scene_info", {})
        self.assertEqual(
            json.loads(result[0].text),
            {"scene_name": "Scene", "objects": []},
        )

    async def test_mutation_arguments_are_not_wrapped_as_kwargs(self) -> None:
        class Adapter:
            def create_primitive(self, **arguments):
                return ObjectMutationResult(
                    arguments["name"], "MESH",
                    TransformData.validated(
                        arguments["location"],
                        arguments["rotation_degrees"],
                        arguments["scale"],
                    ),
                )

            def __getattr__(self, _name):
                raise RuntimeError("unused")

        registry = build_registry(
            scene_collector=lambda: SceneInfoData("Scene", []),
            design_adapter=Adapter(),
        )
        app = _build_app(bridge=LocalBridge(registry), registry=registry)
        result = await app.call_tool("create_primitive", {
            "primitive_type": "plane",
            "name": "Floor",
            "location": [0, 0, 0],
            "rotation_degrees": [0, 0, 0],
            "scale": [5, 5, .1],
        })
        payload = json.loads(result[0].text)
        self.assertEqual(payload["name"], "Floor")


class TestMCPValidation(unittest.TestCase):
    def test_unknown_and_invalid_arguments_rejected(self) -> None:
        with self.assertRaises(MCPClientError):
            MCPClient.validate_arguments(
                {
                    "properties": {},
                    "additionalProperties": False,
                },
                {"unexpected": True},
            )

    def test_blender_unavailable_is_structured(self) -> None:
        result = SocketBridge(port=1, timeout=0.05).call_tool("scene_info")
        self.assertFalse(result.success)
        self.assertIn("Blender unavailable", result.error or "")


class _FakeMCP:
    def __init__(self) -> None:
        self.called = None

    async def list_tools(self):
        return [
            {
                "name": "scene_info",
                "description": "Inspect scene",
                "inputSchema": {
                    "type": "object",
                    "properties": {},
                    "additionalProperties": False,
                },
            }
        ]

    async def call_tool(self, name, arguments):
        self.called = (name, arguments)
        return {"scene_name": "Scene", "objects": []}


class TestOllamaAdapter(unittest.IsolatedAsyncioTestCase):
    async def test_complete_mocked_fallback_flow(self) -> None:
        requests = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            if request.url.path == "/api/version":
                return httpx.Response(200, json={"version": "test"})
            if request.url.path == "/api/tags":
                return httpx.Response(
                    200, json={"models": [{"name": "qwen3-coder-next:latest"}]}
                )
            body = json.loads(request.content)
            if body.get("format") == "json":
                content = '{"tool":"scene_info","arguments":{}}'
            else:
                content = "The scene is empty."
            return httpx.Response(200, json={"message": {"content": content}})

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url="http://test",
        )
        config = RuntimeConfig(ollama_base_url="http://test")
        mcp = _FakeMCP()
        response = await OllamaAdapter(config, client).run(
            "What objects are in the scene?", mcp
        )
        await client.aclose()
        self.assertEqual(response, "The scene is empty.")
        self.assertEqual(mcp.called, ("scene_info", {}))
        chat_payloads = [
            json.loads(r.content)
            for r in requests
            if r.url.path == "/api/chat"
        ]
        self.assertEqual(chat_payloads[0]["format"], "json")
        self.assertNotIn("tools", chat_payloads[0])

    def test_malformed_and_unknown_tool_rejected(self) -> None:
        tools = [{"name": "scene_info", "inputSchema": {"properties": {}}}]
        with self.assertRaises(OllamaError):
            OllamaAdapter.parse_tool_request("not json", tools)
        with self.assertRaises(OllamaError):
            OllamaAdapter.parse_tool_request(
                '{"tool":"execute_python","arguments":{}}', tools
            )

    async def test_missing_ollama_and_model(self) -> None:
        def unavailable(_request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("offline")

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(unavailable), base_url="http://test"
        )
        with self.assertRaises(OllamaError):
            await OllamaAdapter(
                RuntimeConfig(ollama_base_url="http://test"), client
            ).verify()
        await client.aclose()

        def no_model(request: httpx.Request) -> httpx.Response:
            data = {"version": "test"} if request.url.path.endswith("version") else {"models": []}
            return httpx.Response(200, json=data)

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(no_model), base_url="http://test"
        )
        with self.assertRaisesRegex(OllamaError, "model missing"):
            await OllamaAdapter(
                RuntimeConfig(ollama_base_url="http://test"), client
            ).verify()
        await client.aclose()


if __name__ == "__main__":
    unittest.main()
