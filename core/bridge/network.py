"""
NetworkBridge — future generic network transport (HTTP/WebSocket/etc.).

Not implemented. Provides a stable type for DI configuration.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from core.bridge.base import BridgeResult, BridgeState, IBridge


_NOT_IMPLEMENTED = (
    "NetworkBridge is not implemented yet. "
    "No networking is enabled in this milestone. Use LocalBridge."
)


@dataclass
class NetworkBridge(IBridge):
    """
    Placeholder generic network transport.

    All connection and call methods raise :class:`NotImplementedError`.
    """

    base_url: str = "http://127.0.0.1:8765"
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
