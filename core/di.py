"""
Lightweight dependency injection for Blender AI Agent.

Avoids hard-wired global singletons for Bridge / Registry / Services
while still offering optional process-wide defaults for the add-on UI.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional, TypeVar

from core.bridge.base import BridgeResult, IBridge
from core.bridge.local import LocalBridge
from core.constants import TOOL_GET_SCENE_INFO, TOOL_SCENE_INFO
from core.tools.registry import ToolRegistry
from core.tools.scene_info import SceneInfoTool
from core.tools.design import DesignAdapter, build_design_tools
from core.tools.visual import VisualAdapter, build_visual_tools
from core.tools.geometry import GeometryAdapter, build_geometry_tools
from core.tools.animation import AnimationAdapter, build_animation_tools
from core.tools.isolation import IsolationAdapter, build_isolation_tools
from core.tools.loft import LoftAdapter, build_loft_tools
from core.tools.membrane import MembraneAdapter, build_membrane_tools

T = TypeVar("T")


@dataclass
class ServiceContainer:
    """
    Application service container.

    Hold references to the live registry and bridge. Construct via
    :func:`build_container` or supply custom instances for tests.
    """

    registry: ToolRegistry
    bridge: IBridge

    def call_tool(self, tool_name: str, **kwargs: Any) -> BridgeResult[Any]:
        """Delegate to the configured bridge."""
        return self.bridge.call_tool(tool_name, **kwargs)


def build_registry(
    *,
    scene_collector: Optional[Callable[..., object]] = None,
    design_adapter: Optional[DesignAdapter] = None,
    visual_adapter: Optional[VisualAdapter] = None,
    geometry_adapter: Optional[GeometryAdapter] = None,
    animation_adapter: Optional[AnimationAdapter] = None,
    isolation_adapter: Optional[IsolationAdapter] = None,
    loft_adapter: Optional[LoftAdapter] = None,
    membrane_adapter: Optional[MembraneAdapter] = None,
    extra_tools: Optional[list] = None,
) -> ToolRegistry:
    """
    Build a :class:`ToolRegistry` with the standard tool set.

    Args:
        scene_collector: Injected collector for :class:`SceneInfoTool`.
        extra_tools: Optional additional :class:`Tool` instances.
    """
    registry = ToolRegistry(tools={})
    scene_tool = SceneInfoTool(scene_collector=scene_collector)  # type: ignore[arg-type]
    registry.register(scene_tool, aliases=(TOOL_GET_SCENE_INFO,))
    # Ensure both names resolve when mapping-style tests expect them.
    if TOOL_SCENE_INFO not in registry.names():
        registry.register(scene_tool)
    for tool in build_design_tools(design_adapter):
        registry.register(tool)
    for tool in build_visual_tools(visual_adapter):
        registry.register(tool)
    for tool in build_geometry_tools(geometry_adapter):
        registry.register(tool)
    for tool in build_animation_tools(animation_adapter):
        registry.register(tool)
    for tool in build_isolation_tools(isolation_adapter):
        registry.register(tool)
    for tool in build_loft_tools(loft_adapter):
        registry.register(tool)
    for tool in build_membrane_tools(membrane_adapter):
        registry.register(tool)
    if extra_tools:
        for tool in extra_tools:
            registry.register(tool)
    return registry


def build_container(
    *,
    registry: Optional[ToolRegistry] = None,
    bridge: Optional[IBridge] = None,
    scene_collector: Optional[Callable[..., object]] = None,
    design_adapter: Optional[DesignAdapter] = None,
    visual_adapter: Optional[VisualAdapter] = None,
    geometry_adapter: Optional[GeometryAdapter] = None,
    animation_adapter: Optional[AnimationAdapter] = None,
    isolation_adapter: Optional[IsolationAdapter] = None,
    loft_adapter: Optional[LoftAdapter] = None,
    membrane_adapter: Optional[MembraneAdapter] = None,
) -> ServiceContainer:
    """
    Construct a :class:`ServiceContainer` with optional overrides.

    When *registry* is omitted, a default registry is built. When
    *bridge* is omitted, a :class:`LocalBridge` wraps that registry.
    """
    reg = registry if registry is not None else build_registry(
        scene_collector=scene_collector,
        design_adapter=design_adapter,
        visual_adapter=visual_adapter,
        geometry_adapter=geometry_adapter,
        animation_adapter=animation_adapter,
        isolation_adapter=isolation_adapter,
        loft_adapter=loft_adapter,
        membrane_adapter=membrane_adapter,
    )
    br: IBridge = bridge if bridge is not None else LocalBridge(registry=reg)
    return ServiceContainer(registry=reg, bridge=br)


# ---------------------------------------------------------------------------
# Optional process-wide default (add-on operators). Tests should inject.
# ---------------------------------------------------------------------------

_default_container: Optional[ServiceContainer] = None


def get_container() -> ServiceContainer:
    """
    Return the process-wide container, creating a default if needed.

    Prefer explicit injection in libraries and tests. The Blender UI
    operators use this for convenience.
    """
    global _default_container
    if _default_container is None:
        _default_container = build_container()
    return _default_container


def set_container(container: Optional[ServiceContainer]) -> None:
    """Replace or clear the process-wide container (tests / bootstrap)."""
    global _default_container
    _default_container = container


def reset_container() -> None:
    """Clear the process-wide container."""
    set_container(None)
