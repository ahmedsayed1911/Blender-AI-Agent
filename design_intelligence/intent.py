"""Strict schema validation for Qwen-extracted design intent."""

from __future__ import annotations

import json
from typing import Any

from .models import COMPONENT_TYPES, ROOM_TYPES, STYLES, DesignIntent

INTENT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "room_type", "style", "purpose", "requested_components",
        "preferred_colors", "requested_features", "exclusions", "assumptions",
        "lighting_intent",
    ],
    "properties": {
        "room_type": {"type": "string", "enum": list(ROOM_TYPES)},
        "style": {"type": "string", "enum": list(STYLES)},
        "purpose": {"type": "string", "minLength": 1, "maxLength": 200},
        "requested_components": {
            "type": "array", "items": {"type": "string",
            "enum": list(COMPONENT_TYPES)}, "uniqueItems": True, "maxItems": 24,
        },
        **{name: {"type": "array", "items": {"type": "string"},
                  "maxItems": 20} for name in (
                      "preferred_colors", "requested_features", "exclusions",
                      "assumptions",
                  )},
        "lighting_intent": {"type": "string", "maxLength": 80},
    },
}


def parse_design_intent(raw_request: str, value: str | dict[str, Any]
                        ) -> DesignIntent:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Malformed DesignIntent JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("DesignIntent must be a JSON object")
    allowed = set(INTENT_SCHEMA["properties"])
    required = set(INTENT_SCHEMA["required"])
    if set(value) - allowed or required - set(value):
        raise ValueError("DesignIntent fields do not match the strict schema")
    for field in ("requested_components", "preferred_colors",
                  "requested_features", "exclusions", "assumptions"):
        if not isinstance(value[field], list) or not all(
            isinstance(item, str) for item in value[field]
        ):
            raise ValueError(f"{field} must be an array of strings")
    if len(value["requested_components"]) != len(
        set(value["requested_components"])
    ):
        raise ValueError("requested_components must be unique")
    return DesignIntent(
        raw_request, value["room_type"], value["style"], value["purpose"],
        tuple(value["requested_components"]), tuple(value["preferred_colors"]),
        tuple(value["requested_features"]), tuple(value["exclusions"]),
        tuple(value["assumptions"]), value["lighting_intent"],
    )
