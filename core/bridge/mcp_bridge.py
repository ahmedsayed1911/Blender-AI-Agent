"""
MCPBridge — future bridge that speaks MCP as its transport.

Not implemented. Reserved for embedding or proxying tool calls through
an MCP session rather than raw sockets.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from core.bridge.base import BridgeResult, BridgeState, IBridge


_NOT_IMPLEMENTED = (
    "MCPBridge is not implemented yet. "
    "Use LocalBridge inside Blender, or wait for the MCP milestone."
)


@dataclass
class MCPBridge(IBridge):
    """
    Placeholder MCP-session transport.

    All connection and call methods raise :class:`NotImplementedError`.
    """

    endpoint: str = "stdio"
    state: BridgeState = BridgeState.DISCONNECTED
    last_error: Optional[str] = None

    def connect(self) -> None:
        self.state = BridgeState.ERROR
        self.last_error = _NOT_IMPLEMENTED
        raise NotImplementedError(_NOT_IMPLEMENTED)

    def disconnect(self) -> None:
        self.state = BridgeState.DISCONNECTED
        self.last_error = None

    def is_connected(self) -> bool:
        return self.state is BridgeState.CONNECTED

    def call_tool(self, tool_name: str, **kwargs: Any) -> BridgeResult:
        _ = kwargs
        raise NotImplementedError(
            f"{_NOT_IMPLEMENTED} (requested tool={tool_name!r})"
        )
