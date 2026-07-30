"""
MCP-facing tool service for Blender AI Agent.

Uses the canonical :class:`~core.tools.registry.ToolRegistry` for
discovery and an injected :class:`~core.bridge.base.IBridge` (or a
:class:`BlenderBackend` protocol) for execution.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol

from core.bridge.base import IBridge
from core.constants import TOOL_GET_SCENE_INFO, TOOL_SCENE_INFO
from core.models import ToolDescriptor
from core.tools.registry import ToolRegistry, list_tools
from core.tools.scene_info import SceneInfoTool
from core.tools.design import build_design_tools
from core.tools.visual import build_visual_tools
from core.tools.geometry import build_geometry_tools
from core.tools.animation import build_animation_tools
from core.tools.isolation import build_isolation_tools
from core.tools.loft import build_loft_tools
from core.tools.membrane import build_membrane_tools
from mcp_server.schemas import (
    SCENE_INFO_TOOL_SPEC,
    ToolSpec,
    list_tool_specs,
    validate_scene_info_payload,
)
from mcp_server.serialization import serialize_mcp_result

JSONDict = Dict[str, Any]


class BlenderBackend(Protocol):
    """
    Protocol for whatever eventually executes tools inside Blender.

    Milestone 1 has no live backend. Tests and later networking code
    can supply an implementation of this protocol.
    """

    def scene_info(self) -> JSONDict:
        """Return a scene_info dictionary from Blender."""
        ...


def _default_registry() -> ToolRegistry:
    """Registry with SceneInfoTool metadata (no live collector)."""
    registry = ToolRegistry(tools={})
    registry.register(SceneInfoTool(), aliases=(TOOL_GET_SCENE_INFO,))
    for tool in build_design_tools():
        registry.register(tool)
    for tool in build_visual_tools():
        registry.register(tool)
    for tool in build_geometry_tools():
        registry.register(tool)
    for tool in build_animation_tools():
        registry.register(tool)
    for tool in build_isolation_tools():
        registry.register(tool)
    for tool in build_loft_tools():
        registry.register(tool)
    for tool in build_membrane_tools():
        registry.register(tool)
    return registry


@dataclass
class MCPToolService:
    """
    Service object that maps MCP tool names to backend / bridge calls.

    Keeping handlers here (instead of inside ``server.py``) preserves
    a clean split: server = transport, tools = behavior.
    """

    backend: Optional[BlenderBackend] = None
    bridge: Optional[IBridge] = None
    registry: ToolRegistry = field(default_factory=_default_registry)

    def list_specs(self) -> List[ToolSpec]:
        """Return legacy tool specifications (backward compatible)."""
        return list_tool_specs()

    def list_tools(self) -> List[ToolDescriptor]:
        """Discover tools via the canonical registry."""
        return list_tools(self.registry)

    def has_backend(self) -> bool:
        """Return True when a Blender backend is attached."""
        return self.backend is not None

    def has_bridge(self) -> bool:
        """Return True when an execution bridge is attached."""
        return self.bridge is not None

    def call_scene_info(self) -> JSONDict:
        """
        Execute the ``scene_info`` tool.

        Raises:
            RuntimeError: If no backend/bridge is configured.
            ValueError: If the backend returns an invalid payload.
        """
        if self.bridge is not None:
            result = self.bridge.call_tool(TOOL_SCENE_INFO)
            if not result.success or result.data is None:
                raise RuntimeError(result.error or "scene_info failed")
            validated = validate_scene_info_payload(
                serialize_mcp_result(result.data)
            )
            return validated.to_dict()

        if self.backend is None:
            raise RuntimeError(
                "No Blender backend is connected. "
                "Milestone 1 runs scene_info inside the Blender add-on only. "
                "MCP networking lands in a later milestone."
            )
        raw = self.backend.scene_info()
        validated = validate_scene_info_payload(raw)
        return validated.to_dict()

    def call(self, name: str, arguments: Optional[JSONDict] = None) -> JSONDict:
        """
        Dispatch a tool call by name.

        Args:
            name: Tool identifier (e.g. ``scene_info``).
            arguments: Optional argument bag (unused for scene_info).

        Returns:
            JSON-serializable tool result payload.
        """
        _ = arguments  # reserved for future tools
        if name in (SCENE_INFO_TOOL_SPEC.name, TOOL_GET_SCENE_INFO, TOOL_SCENE_INFO):
            return self.call_scene_info()
        # Fall through: if bridge is available, try generic dispatch.
        if self.bridge is not None:
            result = self.bridge.call_tool(name, **(arguments or {}))
            if not result.success or result.data is None:
                raise RuntimeError(result.error or f"Tool '{name}' failed")
            return serialize_mcp_result(result.data)
        known = ", ".join(spec.name for spec in self.list_specs())
        raise KeyError(f"Unknown MCP tool '{name}'. Known: {known}")


def build_default_service(
    backend: Optional[BlenderBackend] = None,
    bridge: Optional[IBridge] = None,
    registry: Optional[ToolRegistry] = None,
) -> MCPToolService:
    """Factory for the default MCP tool service (DI-friendly)."""
    return MCPToolService(
        backend=backend,
        bridge=bridge,
        registry=registry if registry is not None else _default_registry(),
    )
