"""
In-process LocalBridge — primary implementation for milestone 1.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional, cast

from core.bridge.base import BridgeResult, IBridge
from core.constants import TOOL_SCENE_INFO
from core.models import SceneInfoData
from core.tools.registry import ToolRegistry


@dataclass
class LocalBridge(IBridge):
    """
    In-process tool dispatcher.

    Separates UI / MCP hosts from business logic so the same registry can
    later be driven by remote bridges without rewriting callers.
    """

    registry: ToolRegistry
    json_indent: int = 2
    json_ensure_ascii: bool = False

    def call_tool(self, tool_name: str, **kwargs: Any) -> BridgeResult[Any]:
        """
        Invoke a registered tool by name.

        Typed model results remain typed for in-process callers.
        """
        try:
            raw = self.registry.call(tool_name, **kwargs)
        except KeyError as exc:
            return BridgeResult(
                success=False,
                tool=tool_name,
                error=str(exc),
                message=f"Tool lookup failed: {exc}",
            )
        except Exception as exc:  # noqa: BLE001 — surface all tool errors
            return BridgeResult(
                success=False,
                tool=tool_name,
                error=str(exc),
                message=f"Tool '{tool_name}' raised: {exc}",
            )

        return BridgeResult(
            success=True,
            tool=tool_name,
            data=raw,
            message=f"Tool '{tool_name}' completed successfully.",
        )

    def execute_tool(self, tool_name: str, **kwargs: Any) -> BridgeResult[Any]:
        """Compatibility alias for callers that name dispatch as execution."""
        return self.call_tool(tool_name, **kwargs)

    def get_scene_info(self) -> BridgeResult[SceneInfoData]:
        """Convenience method for the primary scene inspection action."""
        return cast(
            BridgeResult[SceneInfoData],
            self.call_tool(TOOL_SCENE_INFO),
        )

    def format_scene_info_json(self) -> str:
        """
        Run ``scene_info`` and return formatted JSON of the scene payload.

        Matches the milestone-1 operator contract.
        """
        return super().format_scene_info_json(
            indent=self.json_indent,
            ensure_ascii=self.json_ensure_ascii,
        )

    def is_connected(self) -> bool:
        return True
