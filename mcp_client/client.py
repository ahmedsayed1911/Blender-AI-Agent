"""Async stdio MCP client used by smoke tests and the Ollama adapter."""

from __future__ import annotations

import json
import os
import sys
from contextlib import AsyncExitStack
from datetime import timedelta
from pathlib import Path
from typing import Any, Optional

from core.config import RuntimeConfig


class MCPClientError(RuntimeError):
    pass


class MCPClient:
    def __init__(
        self,
        command: Optional[str] = None,
        args: Optional[list[str]] = None,
        config: Optional[RuntimeConfig] = None,
    ) -> None:
        self.config = config or RuntimeConfig.from_env()
        self.command = command or sys.executable
        self.args = args or ["-m", "mcp_server.server"]
        self._stack: Optional[AsyncExitStack] = None
        self.session: Any = None
        self._tools_cache: Optional[list[dict[str, Any]]] = None

    async def __aenter__(self) -> MCPClient:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        self._stack = AsyncExitStack()
        params = StdioServerParameters(
            command=self.command,
            args=self.args,
            cwd=Path.cwd(),
            env=dict(os.environ),
        )
        try:
            read, write = await self._stack.enter_async_context(
                stdio_client(params)
            )
            self.session = await self._stack.enter_async_context(
                ClientSession(
                    read,
                    write,
                    read_timeout_seconds=timedelta(
                        seconds=self.config.mcp_timeout
                    ),
                )
            )
            await self.session.initialize()
        except Exception as exc:
            await self._stack.aclose()
            raise MCPClientError(f"MCP client connection failed: {exc}") from exc
        return self

    async def __aexit__(self, *_args: Any) -> None:
        if self._stack is not None:
            await self._stack.aclose()
        self.session = None
        self._tools_cache = None

    async def list_tools(self) -> list[dict[str, Any]]:
        if self.session is None:
            raise MCPClientError("MCP session is not initialized")
        if self._tools_cache is not None:
            return list(self._tools_cache)
        result = await self.session.list_tools()
        self._tools_cache = [
            {
                "name": tool.name,
                "description": tool.description or "",
                "inputSchema": (
                    (tool.meta or {}).get("input_schema") or tool.inputSchema
                ),
                "outputSchema": (
                    (tool.meta or {}).get("output_schema")
                    or getattr(tool, "outputSchema", None)
                ),
                "metadata": tool.meta or {},
            }
            for tool in result.tools
        ]
        return list(self._tools_cache)

    async def call_tool(
        self, name: str, arguments: Optional[dict[str, Any]] = None
    ) -> dict[str, Any]:
        tools = {tool["name"]: tool for tool in await self.list_tools()}
        if name not in tools:
            raise MCPClientError(f"Unknown MCP tool: {name}")
        self.validate_arguments(tools[name]["inputSchema"], arguments or {})
        result = await self.session.call_tool(name, arguments or {})
        if result.isError:
            text = " ".join(getattr(item, "text", "") for item in result.content)
            raise MCPClientError(f"MCP tool execution failed: {text}")
        structured = getattr(result, "structuredContent", None)
        if isinstance(structured, dict):
            return structured
        for item in result.content:
            text = getattr(item, "text", None)
            if text:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    return parsed
        raise MCPClientError("MCP tool returned no structured JSON object")

    @staticmethod
    def validate_arguments(schema: dict[str, Any], arguments: dict[str, Any]) -> None:
        from jsonschema import Draft202012Validator

        errors = sorted(
            Draft202012Validator(schema).iter_errors(arguments),
            key=lambda error: list(error.path),
        )
        if errors:
            raise MCPClientError(f"Invalid tool arguments: {errors[0].message}")
