"""
FastMCP server entry point for Blender AI Agent.

Tools are registered **automatically** from a
:class:`~core.tools.registry.ToolRegistry` via
:func:`~core.mcp_registration.register_tools_with_fastmcp`.

The server uses MCP stdio and a minimal loopback bridge to Blender.
"""

from __future__ import annotations

import sys
from typing import Any, Optional

from core.bridge.base import IBridge
from core.mcp_registration import (
    build_mcp_tool_table,
    register_tools_with_fastmcp,
)
from core.tools.registry import ToolRegistry
from core.bridge.socket_bridge import SocketBridge
from core.config import RuntimeConfig
from mcp_server.tools import MCPToolService, build_default_service

def _build_app(
    service: Optional[MCPToolService] = None,
    bridge: Optional[IBridge] = None,
    registry: Optional[ToolRegistry] = None,
) -> Any:
    """
    Construct a FastMCP application with tools auto-registered.

    Raises:
        ImportError: If the MCP / FastMCP stack is not installed.
    """
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError:
        try:
            from fastmcp import FastMCP  # type: ignore[no-redef]
        except ImportError as exc:
            raise ImportError(
                "FastMCP / MCP SDK is not installed. "
                "Install project requirements to enable the MCP server."
            ) from exc

    tool_service = service or build_default_service()
    reg = registry or tool_service.registry
    config = RuntimeConfig.from_env()
    _bridge: IBridge = bridge or tool_service.bridge or SocketBridge(
        host=config.blender_host,
        port=config.blender_port,
        timeout=config.blender_timeout,
    )

    app = FastMCP(
        name="Blender AI Agent",
        instructions=(
            "You control Blender exclusively through MCP tools. "
            "Never generate raw bpy code during normal operation. "
            "Use scene_info to inspect the active scene."
        ),
    )

    # Automatic registration from ToolRegistry metadata.
    register_tools_with_fastmcp(app, reg, _bridge)
    return app


def describe_milestone_status() -> str:
    """Return a human-readable status string for CLI output."""
    service = build_default_service()
    table = build_mcp_tool_table(service.registry)
    lines = [
        "Blender AI Agent — MCP Server",
        "Architecture: ToolRegistry → Metadata → Auto MCP Registration",
        "Milestone: read-only Blender loopback bridge",
        "",
        "Discovered tools:",
    ]
    for entry in table:
        desc = str(entry.get("description", ""))[:72]
        lines.append(f"  - {entry['name']} [{entry.get('category', '?')}]: {desc}...")
    lines.extend(
        [
            "",
            "Start: python -m mcp_server.server",
        ]
    )
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    """
    CLI entry point.

    Start the FastMCP stdio server.
    """
    _ = argv
    if argv and "--describe" in argv:
        print(describe_milestone_status())
        return 0

    try:
        app = _build_app()
    except ImportError as exc:
        print(f"Cannot start MCP server: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"Failed to build MCP app: {exc}", file=sys.stderr)
        return 1

    run = getattr(app, "run", None)
    if not callable(run):
        print("FastMCP app has no run() method; check SDK version.", file=sys.stderr)
        return 1

    print("Starting Blender AI Agent MCP server (stdio)...", file=sys.stderr)
    run(transport=RuntimeConfig.from_env().mcp_transport)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
