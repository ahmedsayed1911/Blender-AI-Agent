"""Loopback-only Blender bridge runtime, polled on Blender's main thread."""

from __future__ import annotations

import json
import os
import socket
from typing import Any, Optional

from core.serialization import to_json_compatible

from .bridge import default_bridge

_server: Optional["BlenderRuntimeServer"] = None


class BlenderRuntimeServer:
    def __init__(self, host: str, port: int) -> None:
        if host not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Blender bridge must bind to loopback")
        self.host = host
        self.port = port
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind((host, port))
        self.socket.listen(8)
        self.socket.setblocking(False)
        self._rollback_service = None
        self._rollback_state = None

    def close(self) -> None:
        self.socket.close()

    def poll_once(self) -> float:
        try:
            connection, _address = self.socket.accept()
        except BlockingIOError:
            return 0.05
        with connection:
            connection.settimeout(1.0)
            response: dict[str, Any]
            try:
                raw = bytearray()
                while b"\n" not in raw:
                    chunk = connection.recv(65536)
                    if not chunk:
                        break
                    raw.extend(chunk)
                request = json.loads(raw.split(b"\n", 1)[0].decode("utf-8"))
                response = self._dispatch(request)
            except Exception as exc:  # noqa: BLE001
                response = {
                    "success": False,
                    "error": f"{type(exc).__name__}: {exc}",
                    "message": "Blender bridge request failed.",
                }
            connection.sendall(
                (json.dumps(response, separators=(",", ":")) + "\n").encode()
            )
        return 0.0

    def _dispatch(self, request: Any) -> dict[str, Any]:
        if not isinstance(request, dict):
            raise ValueError("Request must be an object")
        request_id = str(request.get("id", ""))
        method = request.get("method")
        if method == "ping":
            return {"id": request_id, "status": "ok"}
        if method == "begin_design_transaction":
            if self._rollback_state is not None:
                raise RuntimeError("A design transaction is already active")
            from .design_service import BlenderDesignService

            self._rollback_service = BlenderDesignService()
            self._rollback_state = self._rollback_service.capture_rollback_state()
            return {"id": request_id, "success": True, "status": "started"}
        if method == "commit_design_transaction":
            if self._rollback_state is None:
                raise RuntimeError("No design transaction is active")
            self._rollback_state = None
            self._rollback_service = None
            return {"id": request_id, "success": True, "status": "committed"}
        if method == "rollback_design_transaction":
            if self._rollback_state is None or self._rollback_service is None:
                raise RuntimeError("No design transaction is active")
            verified = self._rollback_service.rollback_to(self._rollback_state)
            self._rollback_state = None
            self._rollback_service = None
            return {
                "id": request_id,
                "success": verified,
                "status": "rolled_back" if verified else "rollback_mismatch",
                "verified": verified,
            }
        if method != "call_tool":
            raise ValueError(f"Unknown bridge method: {method!r}")
        tool_name = request.get("tool")
        arguments = request.get("arguments", {})
        if not isinstance(tool_name, str) or not tool_name:
            raise ValueError("tool must be a non-empty string")
        if not isinstance(arguments, dict):
            raise ValueError("arguments must be an object")
        tool = default_bridge.registry.require(tool_name)
        schema = tool.input_schema
        allowed = set(schema.get("properties", {}).keys())
        unknown = set(arguments) - allowed
        if unknown or (schema.get("additionalProperties") is False and unknown):
            raise ValueError(f"Unknown arguments: {sorted(unknown)}")
        result = default_bridge.execute_tool(tool_name, **arguments)
        return {
            "id": request_id,
            "success": result.success,
            "tool": result.tool,
            "data": to_json_compatible(result.data),
            "error": result.error,
            "message": result.message,
            "typed_result": (
                f"{type(result.data).__module__}.{type(result.data).__name__}"
                if result.data is not None
                else None
            ),
        }


def start_runtime() -> Optional[BlenderRuntimeServer]:
    global _server
    enabled = os.environ.get("BAA_BLENDER_BRIDGE_ENABLED", "1").lower()
    if enabled in {"0", "false", "no"}:
        return None
    if _server is not None:
        return _server
    host = os.environ.get("BAA_BLENDER_HOST", "127.0.0.1")
    port = int(os.environ.get("BAA_BLENDER_PORT", "8765"))
    _server = BlenderRuntimeServer(host, port)
    try:
        import bpy

        if not bpy.app.timers.is_registered(_timer_poll):
            bpy.app.timers.register(_timer_poll, persistent=True)
    except (ImportError, AttributeError):
        pass
    print(f"Blender AI Agent bridge listening on {host}:{port}")
    return _server


def _timer_poll() -> Optional[float]:
    if _server is None:
        return None
    return _server.poll_once()


def stop_runtime() -> None:
    global _server
    try:
        import bpy

        if bpy.app.timers.is_registered(_timer_poll):
            bpy.app.timers.unregister(_timer_poll)
    except (ImportError, AttributeError):
        pass
    if _server is not None:
        _server.close()
        _server = None


def get_runtime() -> Optional[BlenderRuntimeServer]:
    return _server
