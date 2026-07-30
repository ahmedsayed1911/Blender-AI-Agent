"""
Bridge abstraction for Blender AI Agent.

All execution paths (local UI, future sockets, MCP, network) go through
:class:`IBridge` so implementations stay swappable.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Generic, Optional, TypeVar
from uuid import uuid4

from core.serialization import to_json_compatible
from core.types import JSONDict

BridgeDataT = TypeVar("BridgeDataT")


class BridgeState(str, Enum):
    """Lifecycle state of a bridge connection."""

    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class BridgeResult(Generic[BridgeDataT]):
    """
    Structured outcome of a bridge tool invocation.

    ``data`` remains the typed tool result. Transport adapters serialize it.
    """

    success: bool
    tool: str
    data: Optional[BridgeDataT] = None
    error: Optional[str] = None
    message: str = ""

    def to_dict(self) -> JSONDict:
        """Serialize this result for logging or wire transport."""
        payload: JSONDict = {
            "success": self.success,
            "tool": self.tool,
            "message": self.message,
        }
        if self.data is not None:
            payload["data"] = to_json_compatible(self.data)
        if self.error is not None:
            payload["error"] = self.error
        return payload

    def to_json(self, *, indent: int = 2, ensure_ascii: bool = False) -> str:
        """Pretty-print this result as JSON."""
        return json.dumps(
            self.to_dict(),
            indent=indent,
            ensure_ascii=ensure_ascii,
        )


@dataclass(frozen=True, slots=True)
class BridgeMessage:
    """
    One request or response traveling across a remote bridge.
    """

    id: str
    method: str
    params: JSONDict = field(default_factory=dict)
    result: Optional[JSONDict] = None
    error: Optional[str] = None

    def to_dict(self) -> JSONDict:
        """Serialize the message for a future wire format."""
        payload: JSONDict = {
            "id": self.id,
            "method": self.method,
            "params": self.params,
        }
        if self.result is not None:
            payload["result"] = self.result
        if self.error is not None:
            payload["error"] = self.error
        return payload

    def to_json(self, *, indent: Optional[int] = None) -> str:
        """Serialize to a JSON string."""
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def request(
        cls,
        method: str,
        params: Optional[JSONDict] = None,
    ) -> BridgeMessage:
        """Create a new request message with a fresh id."""
        return cls(
            id=str(uuid4()),
            method=method,
            params=dict(params or {}),
        )


class IBridge(ABC):
    """
    Abstract bridge interface.

    Implementations:
    - :class:`~core.bridge.local.LocalBridge` — in-process (milestone 1)
    - :class:`~core.bridge.socket_bridge.SocketBridge` — future TCP/Unix
    - :class:`~core.bridge.mcp_bridge.MCPBridge` — future MCP transport
    - :class:`~core.bridge.network.NetworkBridge` — future generic network
    """

    @abstractmethod
    def call_tool(self, tool_name: str, **kwargs: Any) -> BridgeResult[Any]:
        """Invoke a named tool and preserve its typed result data."""

    def get_scene_info(self) -> BridgeResult[Any]:
        """Convenience: call the ``scene_info`` tool."""
        from core.constants import TOOL_SCENE_INFO

        return self.call_tool(TOOL_SCENE_INFO)

    def format_scene_info_json(
        self,
        *,
        indent: int = 2,
        ensure_ascii: bool = False,
    ) -> str:
        """Run ``scene_info`` and return formatted JSON of the payload."""
        result = self.get_scene_info()
        if result.success and result.data is not None:
            return json.dumps(
                to_json_compatible(result.data),
                indent=indent,
                ensure_ascii=ensure_ascii,
            )
        return result.to_json(indent=indent, ensure_ascii=ensure_ascii)

    def connect(self) -> None:
        """Open the transport (no-op for local). Override when needed."""
        return None

    def disconnect(self) -> None:
        """Close the transport (no-op for local). Override when needed."""
        return None

    def is_connected(self) -> bool:
        """Return whether the bridge is ready to accept calls."""
        return True
