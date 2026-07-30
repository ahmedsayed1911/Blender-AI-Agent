"""
Shared core package for Blender AI Agent.

Canonical home for models, tool abstractions, bridge interfaces,
serialization, and dependency injection.
"""

from __future__ import annotations

from core.categories import ToolCategory, all_categories
from core.constants import (
    ADDON_BL_IDNAME,
    ADDON_CATEGORY,
    ADDON_NAME,
    PROJECT_NAME,
    PROJECT_VERSION,
    TOOL_GET_SCENE_INFO,
    TOOL_SCENE_INFO,
)
from core.models import (
    ObjectInfo,
    SceneInfo,
    SceneInfoData,
    ToolDescriptor,
    ToolExample,
    ToolResult,
)
from core.serialization import dumps_json, model_to_dict, to_json_dict
from core.types import JSONDict, JSONValue, ObjectType, Vector3

__all__ = [
    "ADDON_BL_IDNAME",
    "ADDON_CATEGORY",
    "ADDON_NAME",
    "JSONDict",
    "JSONValue",
    "ObjectInfo",
    "ObjectType",
    "PROJECT_NAME",
    "PROJECT_VERSION",
    "SceneInfo",
    "SceneInfoData",
    "TOOL_GET_SCENE_INFO",
    "TOOL_SCENE_INFO",
    "ToolCategory",
    "ToolDescriptor",
    "ToolExample",
    "ToolResult",
    "Vector3",
    "all_categories",
    "dumps_json",
    "model_to_dict",
    "to_json_dict",
]
