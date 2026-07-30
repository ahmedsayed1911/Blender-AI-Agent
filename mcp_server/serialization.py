"""Serialization boundary for MCP/FastMCP transport values."""

from __future__ import annotations

from typing import Any

from core.serialization import to_json_dict
from core.types import JSONDict


def serialize_mcp_result(value: Any) -> JSONDict:
    """Convert a typed execution result into an MCP JSON object."""
    return to_json_dict(value)
