"""
Tool framework package.

Public API for tool authors and hosts (add-on, MCP server).
"""

from __future__ import annotations

from core.tools.base import PermissionLevel, Tool, ToolMetadata
from core.tools.compatibility import CallableTool, ToolDefinition, ToolHandler
from core.tools.registry import ToolRegistry, list_tools
from core.tools.scene_info import SceneInfoTool, build_scene_info_tool

__all__ = [
    "CallableTool",
    "PermissionLevel",
    "SceneInfoTool",
    "Tool",
    "ToolDefinition",
    "ToolHandler",
    "ToolMetadata",
    "ToolRegistry",
    "build_scene_info_tool",
    "list_tools",
]
