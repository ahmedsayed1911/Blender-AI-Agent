"""CLI smoke test for MCP discovery and a selected tool."""

from __future__ import annotations

import argparse
import asyncio
import json

from mcp_client.client import MCPClient


async def _run(tool: str) -> None:
    async with MCPClient() as client:
        tools = await client.list_tools()
        print("MCP_TOOLS=" + json.dumps(tools))
        result = await client.call_tool(tool, {})
        print("MCP_RESULT=" + json.dumps(result))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tool", default="scene_info")
    args = parser.parse_args()
    asyncio.run(_run(args.tool))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
