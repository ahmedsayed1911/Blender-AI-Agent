"""
MCP ↔ Blender bridge facade.

Re-exports canonical bridge types and keeps the legacy
:class:`BlenderBridge` name as an alias of :class:`NetworkBridge`
behavior for backward compatibility.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from core.bridge.base import BridgeMessage, BridgeResult, BridgeState, IBridge
from core.bridge.local import LocalBridge
from core.bridge.mcp_bridge import MCPBridge
from core.bridge.network import NetworkBridge
from core.bridge.socket_bridge import SocketBridge

JSONDict = Dict[str, Any]


@dataclass
class BlenderBridge(NetworkBridge):
    """
    Legacy name for the (not yet implemented) remote Blender connection.

    Milestone 1: remains disconnected. Calling :meth:`invoke` raises a
    clear error so callers know networking is not enabled yet.
    """

    host: str = "127.0.0.1"
    port: int = 8765

    def __post_init__(self) -> None:
        # Map host/port onto NetworkBridge base_url for clarity.
        self.base_url = f"http://{self.host}:{self.port}"

    def invoke(self, method: str, params: Optional[JSONDict] = None) -> BridgeMessage:
        """
        Send a tool/control request to Blender and wait for a response.

        Raises:
            NotImplementedError: Always until networking is implemented.
        """
        request = BridgeMessage.request(method=method, params=params)
        if not self.is_connected():
            raise NotImplementedError(
                "Blender bridge is not connected. "
                "Milestone 1 does not implement networking. "
                f"Dropped request: {request.to_json()}"
            )
        raise NotImplementedError("Bridge transport is not implemented yet.")

    def scene_info(self) -> JSONDict:
        """
        Convenience wrapper for the ``scene_info`` tool over the bridge.

        Raises:
            NotImplementedError: Until networking is implemented.
        """
        response = self.invoke("scene_info")
        if response.error:
            raise RuntimeError(response.error)
        if response.result is None:
            raise RuntimeError("Bridge returned an empty scene_info result.")
        return response.result

    def call_tool(self, tool_name: str, **kwargs: Any) -> BridgeResult:
        """IBridge implementation — not available yet."""
        _ = kwargs
        try:
            self.invoke(tool_name)
        except NotImplementedError:
            raise
        return BridgeResult(success=False, tool=tool_name, error="unreachable")


def create_bridge(host: str = "127.0.0.1", port: int = 8765) -> BlenderBridge:
    """Factory for a disconnected :class:`BlenderBridge` instance."""
    return BlenderBridge(host=host, port=port)


__all__ = [
    "BlenderBridge",
    "BridgeMessage",
    "BridgeResult",
    "BridgeState",
    "IBridge",
    "LocalBridge",
    "MCPBridge",
    "NetworkBridge",
    "SocketBridge",
    "create_bridge",
]
