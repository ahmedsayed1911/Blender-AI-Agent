"""
Transport-layer serialization helpers.

Business logic returns typed models. JSON conversion happens only here
(and at bridge/MCP edges that call into this module).
"""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from enum import Enum
from typing import Any, Dict, List, Mapping, Optional, Sequence

from core.types import JSONDict, JSONValue, Vector3


def vector3_to_list(value: Vector3 | Sequence[float]) -> List[float]:
    """Convert a 3-vector to a JSON-friendly list of floats."""
    return [float(value[0]), float(value[1]), float(value[2])]


def to_json_compatible(value: Any) -> JSONValue:
    """
    Recursively convert *value* into a JSON-compatible structure.

    Supports:
    - objects with ``to_dict()``
    - dataclasses
    - enums
    - mappings / sequences
    - primitives
    """
    if value is None or isinstance(value, (str, int, float, bool)):
        return value

    if isinstance(value, Enum):
        return value.value

    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return to_json_compatible(to_dict())

    if is_dataclass(value) and not isinstance(value, type):
        return to_json_compatible(asdict(value))

    if isinstance(value, Mapping):
        return {str(k): to_json_compatible(v) for k, v in value.items()}

    if isinstance(value, (list, tuple)):
        # Preserve plain 3-tuples of numbers as lists (vectors).
        return [to_json_compatible(item) for item in value]

    if isinstance(value, (set, frozenset)):
        return [to_json_compatible(item) for item in value]

    # Fallback: string representation (should be rare).
    return str(value)


def to_json_dict(value: Any) -> JSONDict:
    """
    Convert *value* to a JSON object (dict).

    Non-mapping results are wrapped as ``{"value": ...}`` so transport
    layers always receive a dictionary payload.
    """
    converted = to_json_compatible(value)
    if isinstance(converted, dict):
        return converted  # type: ignore[return-value]
    return {"value": converted}


def dumps_json(
    value: Any,
    *,
    indent: Optional[int] = 2,
    ensure_ascii: bool = False,
) -> str:
    """Serialize *value* to a JSON string via :func:`to_json_compatible`."""
    return json.dumps(
        to_json_compatible(value),
        indent=indent,
        ensure_ascii=ensure_ascii,
    )


def model_to_dict(model: Any) -> Dict[str, Any]:
    """
    Convert a model instance to a plain dict.

    Prefer model-specific ``to_dict()`` when available.
    """
    return to_json_dict(model)
