"""
Local tool registry facade for the Blender add-on.

Re-exports the canonical tool framework from ``core`` and wires the
default registry with :class:`~core.tools.scene_info.SceneInfoTool`.

Backward compatible with the milestone-1 API:
``ToolDefinition``, ``ToolRegistry``, ``TOOL_SCENE_INFO``, etc.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional

from . import bootstrap as _bootstrap  # noqa: F401

from core.constants import TOOL_GET_SCENE_INFO, TOOL_SCENE_INFO
from core.di import build_registry
from core.tools.base import PermissionLevel, Tool, ToolMetadata
from core.tools.compatibility import CallableTool, ToolDefinition, ToolHandler
from core.tools.registry import ToolRegistry, list_tools
from core.tools.scene_info import SceneInfoTool, build_scene_info_tool
from core.types import JSONDict

from . import scene as scene_module


class _LazyBlenderDesignAdapter:
    """Delay importing bpy-backed code until a mutation actually executes."""

    def __getattr__(self, name: str):
        from .design_service import BlenderDesignService

        return getattr(BlenderDesignService(), name)


def _build_default_registry() -> ToolRegistry:
    """Construct the default local registry with SceneInfoTool bound."""
    return build_registry(
        scene_collector=scene_module.collect_scene_info,
        design_adapter=_LazyBlenderDesignAdapter(),
        visual_adapter=_LazyBlenderDesignAdapter(),
        geometry_adapter=_LazyBlenderDesignAdapter(),
        animation_adapter=_LazyBlenderDesignAdapter(),
        isolation_adapter=_LazyBlenderDesignAdapter(),
        loft_adapter=_LazyBlenderDesignAdapter(),
        membrane_adapter=_LazyBlenderDesignAdapter(),
    )


def _build_default_registry_mapping() -> Dict[str, Tool]:
    """
    Legacy helper used by older code paths.

    Returns a mapping with both ``scene_info`` and ``get_scene_info`` keys
    pointing at the same tool instance (alias behavior).
    """
    registry = _build_default_registry()
    return {name: registry.get(name) for name in registry.names()}


class _DefaultRegistryProxy(ToolRegistry):
    """
    ToolRegistry that lazily builds defaults when constructed with no args.

    ``ToolRegistry()`` historically registered scene_info automatically.
    """

    def __init__(
        self,
        tools: Optional[Mapping[str, Any]] = None,
        **kwargs: Any,
    ) -> None:
        if tools is None and not kwargs:
            # Preserve milestone-1 default: empty-arg constructor loads
            # the standard tool set with scene_info aliases.
            super().__init__(tools=_build_default_registry_mapping())
        else:
            super().__init__(tools=tools, **kwargs)


# Public name stays ToolRegistry for imports; default ctor is enhanced.
# Tests that pass tools={} still get an empty registry.
ToolRegistry = _DefaultRegistryProxy  # type: ignore[misc, assignment]


# Module-level default registry (operators / convenience). Prefer DI.
default_registry: ToolRegistry = ToolRegistry()


def scene_info_tool() -> JSONDict:
    """
    Convenience wrapper: invoke ``scene_info`` via the default registry.

    Returns a JSON dict for backward compatibility (transport-ready).
    """
    from core.serialization import to_json_dict

    result = default_registry.call(TOOL_SCENE_INFO)
    return to_json_dict(result)


__all__ = [
    "CallableTool",
    "PermissionLevel",
    "SceneInfoTool",
    "TOOL_GET_SCENE_INFO",
    "TOOL_SCENE_INFO",
    "Tool",
    "ToolDefinition",
    "ToolHandler",
    "ToolMetadata",
    "ToolRegistry",
    "build_scene_info_tool",
    "default_registry",
    "list_tools",
    "scene_info_tool",
]
