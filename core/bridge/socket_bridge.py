"""Minimal loopback JSON-lines bridge to a running Blender add-on."""

from __future__ import annotations

from dataclasses import dataclass
import json
import socket
from typing import Any, Optional
from uuid import uuid4

from core.bridge.base import BridgeResult, BridgeState, IBridge


@dataclass
class SocketBridge(IBridge):
    """One-request-per-connection bridge; intentionally narrow in scope."""

    host: str = "127.0.0.1"
    port: int = 8765
    timeout: float = 10.0
    state: BridgeState = BridgeState.DISCONNECTED
    last_error: Optional[str] = None

    def connect(self) -> None:
        response = self._exchange({"id": str(uuid4()), "method": "ping"})
        if response.get("status") != "ok":
            raise ConnectionError("Blender bridge health check failed")
        self.state = BridgeState.CONNECTED
        self.last_error = None

    def disconnect(self) -> None:
        self.state = BridgeState.DISCONNECTED
        self.last_error = None

    def is_connected(self) -> bool:
        return self.state is BridgeState.CONNECTED

    def call_tool(self, tool_name: str, **kwargs: Any) -> BridgeResult[Any]:
        try:
            response = self._exchange(
                {
                    "id": str(uuid4()),
                    "method": "call_tool",
                    "tool": tool_name,
                    "arguments": kwargs,
                }
            )
        except (OSError, TimeoutError, ValueError) as exc:
            self.state = BridgeState.ERROR
            self.last_error = str(exc)
            return BridgeResult(
                success=False,
                tool=tool_name,
                error=f"Blender unavailable: {exc}",
                message="Start Blender and enable the Blender AI Agent add-on.",
            )
        if not response.get("success", False):
            return BridgeResult(
                success=False,
                tool=tool_name,
                error=str(response.get("error", "Tool execution failed")),
                message=str(response.get("message", "")),
            )
        data: Any = response.get("data")
        if tool_name in {"scene_info", "get_scene_info"} and isinstance(data, dict):
            from core.models import SceneInfoData

            data = SceneInfoData.from_dict(data)
        self.state = BridgeState.CONNECTED
        return BridgeResult(
            success=True,
            tool=tool_name,
            data=data,
            message=str(response.get("message", "")),
        )

    def begin_design_transaction(self) -> None:
        response = self._exchange(
            {"id": str(uuid4()), "method": "begin_design_transaction"}
        )
        if not response.get("success"):
            raise RuntimeError(response.get("error", "Could not start transaction"))

    def commit_design_transaction(self) -> None:
        response = self._exchange(
            {"id": str(uuid4()), "method": "commit_design_transaction"}
        )
        if not response.get("success"):
            raise RuntimeError(response.get("error", "Could not commit transaction"))

    def rollback_design_transaction(self) -> bool:
        response = self._exchange(
            {"id": str(uuid4()), "method": "rollback_design_transaction"}
        )
        return bool(response.get("success") and response.get("verified"))

    def _exchange(self, request: dict[str, Any]) -> dict[str, Any]:
        payload = (json.dumps(request, separators=(",", ":")) + "\n").encode()
        try:
            with socket.create_connection(
                (self.host, self.port), timeout=self.timeout
            ) as connection:
                connection.settimeout(self.timeout)
                connection.sendall(payload)
                received = bytearray()
                while b"\n" not in received:
                    chunk = connection.recv(65536)
                    if not chunk:
                        break
                    received.extend(chunk)
        except socket.timeout as exc:
            raise TimeoutError(
                f"Blender bridge timed out after {self.timeout}s"
            ) from exc
        if not received:
            raise ConnectionError("Blender bridge returned no response")
        result = json.loads(received.split(b"\n", 1)[0].decode("utf-8"))
        if not isinstance(result, dict):
            raise ValueError("Blender bridge returned a non-object response")
        return result
