"""Milestone 2 end-to-end Qwen → MCP → Blender read-only demo."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from core.config import RuntimeConfig
from mcp_client.client import MCPClient
from ollama_adapter.client import OllamaAdapter


async def _run(prompt: str) -> None:
    config = RuntimeConfig.from_env()
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(levelname)s %(message)s",
    )
    log = logging.getLogger("blender_ai_agent")
    log.info("Connecting to MCP server")
    async with MCPClient(config=config) as mcp:
        tools = await mcp.list_tools()
        log.info("Discovered MCP tools: %s", ", ".join(t["name"] for t in tools))
        log.info("Sending prompt to %s", config.ollama_model)
        response = await OllamaAdapter(config).run(prompt, mcp)
    print(response)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "prompt",
        nargs="?",
        default="What objects are in the current Blender scene?",
    )
    args = parser.parse_args()
    asyncio.run(_run(args.prompt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
