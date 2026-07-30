"""
MCP server package for Blender AI Agent.

Modules define schemas, tool services, and automatic FastMCP registration
hooks. Networking is not enabled by default.
"""

from __future__ import annotations

__all__ = [
    "schemas",
    "tools",
    "bridge",
    "server",
]
