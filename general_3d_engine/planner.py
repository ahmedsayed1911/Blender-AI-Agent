"""Strict semantic structure planning.

Qwen proposes *structure only*: which reusable composition patterns to invoke
and with what bounded parameters. It never emits Blender code, bpy, operators,
MCP calls, or free-form geometry. Everything it returns is validated,
clamped, and normalized here before any Blender mutation, and deterministic
policy always wins over the model.
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

from .grammar import PATTERNS, PatternRequest
from .limits import (
    MAX_CHAIN_SEGMENTS, MAX_PATTERN_REQUESTS, MAX_RADIAL_COUNT,
    MAX_RELATIVE_DIMENSION, MAX_REPEAT, MAX_STACK_SECTIONS,
    MIN_RELATIVE_DIMENSION,
)
from .materials import MATERIAL_LIBRARY, resolve_material_role
from .models import AttachmentKind, GeometryHint, ObjectFamily

_PATTERN_NAMES = sorted(PATTERNS)
_HINTS = sorted(item.value for item in GeometryHint)
_ATTACHMENTS = sorted(item.value for item in AttachmentKind)
_FAMILIES = sorted(item.value for item in ObjectFamily)
_MATERIALS = sorted(MATERIAL_LIBRARY)

_ID = {"type": "string", "minLength": 1, "maxLength": 40,
       "pattern": r"^[a-z][a-z0-9_]{0,39}$"}
_VEC3 = {"type": "array", "items": {"type": "number"},
         "minItems": 3, "maxItems": 3}

_PART_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    # 'count' is required so the model must state how many of each part it
    # means; left optional it silently defaulted to 1 and "three engines"
    # produced one engine.
    "required": [
        "pattern", "role", "parent", "material", "size", "offset", "count",
    ],
    "properties": {
        "pattern": {"type": "string", "enum": _PATTERN_NAMES},
        "role": _ID,
        "parent": {"anyOf": [_ID, {"type": "null"}]},
        "material": {"type": "string", "enum": _MATERIALS},
        "size": _VEC3,
        "offset": _VEC3,
        "orientation": _VEC3,
        "geometry_hint": {"type": "string", "enum": _HINTS},
        "attachment": {"type": "string", "enum": _ATTACHMENTS},
        "count": {"type": "integer", "minimum": 1, "maximum": MAX_REPEAT},
        "spread": {"type": "number", "minimum": 0, "maximum": 4},
        "taper": {"type": "number", "minimum": .3, "maximum": 1},
        "grounded": {"type": "boolean"},
    },
}

STRUCTURE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["family", "root", "parts"],
    "properties": {
        "family": {"type": "string", "enum": _FAMILIES},
        "root": _PART_SCHEMA,
        "parts": {
            "type": "array", "minItems": 1,
            "maxItems": MAX_PATTERN_REQUESTS - 1, "items": _PART_SCHEMA,
        },
    },
}

PLANNER_INSTRUCTIONS = (
    "You are a semantic 3D structure planner. Return ONE JSON object only. "
    "Never emit Python, bpy, Blender operators, MCP calls, code, expressions, "
    "markdown, or comments. You describe WHICH PARTS an object has, not how to "
    "build them.\n"
    f"Allowed composition patterns: {_PATTERN_NAMES}. "
    "'single' makes one part. 'bilateral_appendages' makes mirrored left/right "
    "pairs (set count=2 for one pair, 4 for two pairs) and uses 'spread' as the "
    "sideways distance from centre. 'radial_appendages' distributes count parts "
    "around the vertical axis at radius 'spread'. 'stacked_sections' stacks "
    "count tiers upward. 'segmented_chain' runs count segments forward. "
    "'repeated_band' repeats count parts spaced along 'spread'.\n"
    f"Allowed geometry hints: {_HINTS}. "
    f"Allowed materials: {_MATERIALS}. "
    f"Allowed attachments: {_ATTACHMENTS}. "
    f"Allowed families: {_FAMILIES}.\n"
    "Units are metres and the object should be roughly 1-4 m in its largest "
    "dimension. 'size' is the part's own [x, y, z] extent. 'offset' is the "
    "part's centre position [x, y, z] where +x is forward and +z is up. Build "
    "the object standing on the ground: put z=0 at the bottom and set "
    "grounded=true on the parts that touch the floor. 'root' must have "
    "parent=null; every other part's 'parent' must be the 'role' of an earlier "
    "part. For patterns that emit multiple parts, children reference the "
    "generated name pattern only when the plan itself defines it, so prefer "
    "attaching children to the root or to a 'single' part.\n"
    "Every part must state 'count'. Use 1 for a single part. When the "
    "description says how many of something there are (three engines, four "
    "legs, six windows), set 'count' to exactly that number and choose a "
    "repeating pattern: 'radial_appendages' around an axis, "
    "'bilateral_appendages' for mirrored pairs, 'repeated_band' along a line. "
    "A 'radial_appendages' part with count=1 is almost always wrong.\n"
    "Include every part a person would expect the object to have."
)


def _vector(value: Any, name: str, *, positive: bool) -> tuple[float, float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{name} must contain three numbers")
    numbers = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise ValueError(f"{name} must contain three numbers")
        numbers.append(float(item))
    if positive:
        numbers = [
            min(MAX_RELATIVE_DIMENSION, max(MIN_RELATIVE_DIMENSION, item))
            for item in numbers
        ]
    else:
        numbers = [max(-20.0, min(20.0, item)) for item in numbers]
    return (numbers[0], numbers[1], numbers[2])


_PATTERN_COUNT_LIMIT = {
    "segmented_chain": MAX_CHAIN_SEGMENTS,
    "stacked_sections": MAX_STACK_SECTIONS,
    "radial_appendages": MAX_RADIAL_COUNT,
    "repeated_band": MAX_REPEAT,
    "bilateral_appendages": MAX_REPEAT,
    "single": 1,
    "axial_body": 1,
}


def _pattern_request(data: dict, *, parent_override: str | None,
                     known_roles: set[str]) -> PatternRequest:
    unknown = set(data) - set(_PART_SCHEMA["properties"])
    if unknown:
        raise ValueError(f"Unknown structure fields: {sorted(unknown)}")
    missing = set(_PART_SCHEMA["required"]) - set(data)
    if missing:
        raise ValueError(f"Missing structure fields: {sorted(missing)}")

    pattern = str(data["pattern"])
    if pattern not in PATTERNS:
        raise ValueError(f"Unsupported composition pattern: {pattern}")
    role = str(data["role"])
    if not role.replace("_", "").isalnum() or not role[0].isalpha():
        raise ValueError(f"Unsafe component role: {role}")

    parent = parent_override
    if parent_override is None:
        proposed = data.get("parent")
        parent = str(proposed) if proposed else None
        if parent is not None and parent not in known_roles:
            # Policy wins: reattach to a known ancestor rather than trusting a
            # dangling reference.
            parent = next(iter(known_roles)) if known_roles else None

    count = int(data.get("count", 1) or 1)
    count = max(1, min(count, _PATTERN_COUNT_LIMIT.get(pattern, MAX_REPEAT)))
    if pattern == "bilateral_appendages" and count % 2:
        count += 1

    hint = str(data.get("geometry_hint", GeometryHint.BOX.value))
    attachment = str(data.get("attachment", AttachmentKind.CENTER.value))
    return PatternRequest(
        pattern=pattern,
        role=role,
        parent_id=parent,
        material_role=resolve_material_role(str(data["material"])),
        size=_vector(data["size"], "size", positive=True),
        offset=_vector(data["offset"], "offset", positive=False),
        orientation=_vector(
            data.get("orientation", (0, 0, 0)), "orientation", positive=False
        ),
        geometry_hint=(
            GeometryHint(hint) if hint in _HINTS else GeometryHint.BOX
        ),
        attachment=(
            AttachmentKind(attachment) if attachment in _ATTACHMENTS
            else AttachmentKind.CENTER
        ),
        count=count,
        spread=max(0.0, min(4.0, float(data.get("spread", 0.0) or 0.0))),
        taper=max(.3, min(1.0, float(data.get("taper", 1.0) or 1.0))),
        grounded=bool(data.get("grounded", False)),
    )


def parse_structure_plan(
    payload: str | dict,
) -> tuple[ObjectFamily, PatternRequest, tuple[PatternRequest, ...]]:
    """Validate and normalize a proposed structure. Raises on unusable input."""
    if isinstance(payload, str):
        try:
            data = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Malformed structure plan JSON: {exc}") from exc
    elif isinstance(payload, dict):
        data = payload
    else:
        raise TypeError("Structure plan must be JSON text or a mapping")

    unknown = set(data) - set(STRUCTURE_SCHEMA["properties"])
    if unknown:
        raise ValueError(f"Unknown structure plan fields: {sorted(unknown)}")
    missing = set(STRUCTURE_SCHEMA["required"]) - set(data)
    if missing:
        raise ValueError(f"Missing structure plan fields: {sorted(missing)}")

    family_value = str(data["family"])
    if family_value not in _FAMILIES:
        raise ValueError(f"Unsupported object family: {family_value}")
    family = ObjectFamily(family_value)

    parts_data = data["parts"]
    if not isinstance(parts_data, list) or not parts_data:
        raise ValueError("structure plan requires at least one part")
    if len(parts_data) + 1 > MAX_PATTERN_REQUESTS:
        raise ValueError(
            f"structure plan exceeds {MAX_PATTERN_REQUESTS} pattern requests"
        )

    root = replace(
        _pattern_request(data["root"], parent_override=None, known_roles=set()),
        parent_id=None,
    )

    known_roles = {root.role}
    parts: list[PatternRequest] = []
    for item in parts_data:
        if not isinstance(item, dict):
            raise ValueError("each structure part must be an object")
        request = _pattern_request(
            item, parent_override=None, known_roles=set(known_roles)
        )
        if request.role in known_roles:
            continue  # deterministic de-duplication
        if request.parent_id is None:
            request = replace(request, parent_id=root.role)
        parts.append(request)
        known_roles.add(request.role)

    if not parts:
        raise ValueError("structure plan produced no usable parts")
    return family, root, tuple(parts)


def build_planner_prompt(prompt: str) -> str:
    return f"{PLANNER_INSTRUCTIONS}\nDescribe this object: {prompt}"
