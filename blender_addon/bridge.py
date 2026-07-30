"""
Bridge facade for the Blender add-on.

Exposes :class:`~core.bridge.local.LocalBridge` and the ``IBridge``
family, plus a process-default bridge for operators (overridable via DI).
"""

from __future__ import annotations

import traceback
from typing import Optional

from . import bootstrap as _bootstrap  # noqa: F401

from core.bridge.base import (
    BridgeMessage,
    BridgeResult,
    BridgeState,
    IBridge,
)
from core.bridge.local import LocalBridge
from core.bridge.mcp_bridge import MCPBridge
from core.bridge.network import NetworkBridge
from core.bridge.socket_bridge import SocketBridge
from core.di import (
    ServiceContainer,
    build_container,
    get_container,
    reset_container,
    set_container,
)

from .tools import default_registry


def create_local_bridge(registry=None) -> LocalBridge:  # type: ignore[no-untyped-def]
    """Factory for a :class:`LocalBridge` with optional registry injection."""
    return LocalBridge(registry=registry if registry is not None else default_registry)


# Shared bridge instance for operators. Tests may construct their own or
# call set_container() / replace default_bridge.
default_bridge: LocalBridge = LocalBridge(registry=default_registry)


def configure_defaults(
    *,
    registry=None,  # type: ignore[no-untyped-def]
    bridge: Optional[IBridge] = None,
) -> ServiceContainer:
    """
    Wire process-wide defaults (DI entry point for the add-on).

    Updates :data:`default_bridge` and the global container.
    """
    global default_bridge
    container = build_container(registry=registry, bridge=bridge)
    if isinstance(container.bridge, LocalBridge):
        default_bridge = container.bridge
    set_container(container)
    return container


def format_exception_for_log(exc: BaseException) -> str:
    """Return a multi-line traceback string for Blender's console."""
    return "".join(
        traceback.format_exception(type(exc), exc, exc.__traceback__)
    )


__all__ = [
    "BridgeMessage",
    "BridgeResult",
    "BridgeState",
    "IBridge",
    "LocalBridge",
    "MCPBridge",
    "NetworkBridge",
    "ServiceContainer",
    "SocketBridge",
    "configure_defaults",
    "create_local_bridge",
    "default_bridge",
    "format_exception_for_log",
    "get_container",
    "reset_container",
    "set_container",
]
