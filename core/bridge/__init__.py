"""
Bridge package — swappable execution transports.
"""

from __future__ import annotations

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

__all__ = [
    "BridgeMessage",
    "BridgeResult",
    "BridgeState",
    "IBridge",
    "LocalBridge",
    "MCPBridge",
    "NetworkBridge",
    "SocketBridge",
]
