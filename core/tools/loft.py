"""Controlled multi-section loft: the shape workhorse for refined forms.

The existing profiled segment sweeps three rings of a circular/elliptical
cross-section, which is why refined-looking forms were not expressible: a
sword blade needs a lens cross-section narrowing to a tip, a hull needs a
shaped nose and tail, a limb needs a mid-length bulge.

This tool sweeps an explicit list of cross-sections along an explicit path.
It accepts no code, operators, expressions, or filesystem paths, and its
vertex count is bounded by construction (len(path) x sides).
"""

from __future__ import annotations

from typing import Any, Protocol

from core.categories import ToolCategory
from core.design_models import finite, object_name, vector3
from core.geometry_models import GeometryObjectResult
from core.models import ToolExample
from core.tools.base import PermissionLevel, Tool, ToolMetadata

NAME = {"type": "string", "minLength": 1, "maxLength": 63,
        "pattern": r"^[A-Za-z][A-Za-z0-9_ -]{0,62}$"}
V3 = {"type": "array", "items": {"type": "number"},
      "minItems": 3, "maxItems": 3}
OWNERSHIP = {
    "plan_id": NAME, "job_id": NAME, "revision_id": NAME,
    "component_id": NAME, "semantic_role": NAME,
}

# Allowlisted cross-section shapes. No free-form outlines.
SECTION_PROFILES = (
    "circular", "elliptical", "rounded_rectangular", "lens", "hexagonal",
    "teardrop",
)

MAX_SECTIONS = 16
MIN_SECTIONS = 2
MAX_SIDES = 32
MIN_SIDES = 6
MAX_VERTICES = 8192
MAX_EXTENT = 40.0

_SECTION_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["width", "height", "profile"],
    "properties": {
        "width": {"type": "number", "minimum": .001, "maximum": 20},
        "height": {"type": "number", "minimum": .001, "maximum": 20},
        "profile": {"type": "string", "enum": list(SECTION_PROFILES)},
        "roll_degrees": {"type": "number", "minimum": -180, "maximum": 180},
        "corner_radius": {"type": "number", "minimum": 0, "maximum": 1},
    },
}

LOFT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        *OWNERSHIP, "name", "path", "sections", "sides", "capped", "smooth",
        "material_role",
    ],
    "properties": {
        **OWNERSHIP,
        "name": NAME,
        "path": {
            "type": "array", "items": V3,
            "minItems": MIN_SECTIONS, "maxItems": MAX_SECTIONS,
        },
        "sections": {
            "type": "array", "items": _SECTION_SCHEMA,
            "minItems": MIN_SECTIONS, "maxItems": MAX_SECTIONS,
        },
        "sides": {"type": "integer", "minimum": MIN_SIDES, "maximum": MAX_SIDES},
        "capped": {"type": "boolean"},
        "smooth": {"type": "boolean"},
        "material_role": NAME,
    },
}


class LoftAdapter(Protocol):
    def create_lofted_form(self, **arguments) -> GeometryObjectResult: ...


def validate_loft_arguments(arguments: dict[str, Any]) -> None:
    missing = set(LOFT_SCHEMA["required"]) - set(arguments)
    unknown = set(arguments) - set(LOFT_SCHEMA["properties"])
    if missing:
        raise ValueError(f"Missing required arguments: {sorted(missing)}")
    if unknown:
        raise ValueError(f"Unknown arguments: {sorted(unknown)}")
    for field in (*OWNERSHIP, "name", "material_role"):
        object_name(arguments[field], field)

    path = arguments["path"]
    sections = arguments["sections"]
    if not isinstance(path, list) or not isinstance(sections, list):
        raise ValueError("path and sections must be arrays")
    if not MIN_SECTIONS <= len(path) <= MAX_SECTIONS:
        raise ValueError(
            f"path requires {MIN_SECTIONS}..{MAX_SECTIONS} points"
        )
    if len(sections) != len(path):
        raise ValueError("sections must match path length exactly")

    previous = None
    for point in path:
        current = vector3(point, "path point")
        if any(abs(value) > MAX_EXTENT for value in current):
            raise ValueError("path point exceeds the safe extent")
        if previous is not None and current == previous:
            raise ValueError("path contains coincident consecutive points")
        previous = current

    for section in sections:
        if not isinstance(section, dict):
            raise ValueError("each section must be an object")
        section_unknown = set(section) - set(_SECTION_SCHEMA["properties"])
        if section_unknown:
            raise ValueError(f"Unknown section fields: {sorted(section_unknown)}")
        section_missing = set(_SECTION_SCHEMA["required"]) - set(section)
        if section_missing:
            raise ValueError(f"Missing section fields: {sorted(section_missing)}")
        finite(section["width"], "section width", minimum=.001, maximum=20)
        finite(section["height"], "section height", minimum=.001, maximum=20)
        if section["profile"] not in SECTION_PROFILES:
            raise ValueError(f"Unsupported section profile: {section['profile']}")
        if "roll_degrees" in section:
            finite(section["roll_degrees"], "roll_degrees",
                   minimum=-180, maximum=180)
        if "corner_radius" in section:
            finite(section["corner_radius"], "corner_radius",
                   minimum=0, maximum=1)

    sides = arguments["sides"]
    if isinstance(sides, bool) or not isinstance(sides, int):
        raise ValueError("sides must be an integer")
    if not MIN_SIDES <= sides <= MAX_SIDES:
        raise ValueError(f"sides must be {MIN_SIDES}..{MAX_SIDES}")
    if len(path) * sides > MAX_VERTICES:
        raise ValueError("lofted form exceeds the vertex limit")
    for field in ("capped", "smooth"):
        if not isinstance(arguments[field], bool):
            raise ValueError(f"{field} must be a boolean")


class CreateLoftedFormTool(Tool[GeometryObjectResult]):
    tool_name = "create_lofted_form"

    def __init__(self, adapter: LoftAdapter | None = None) -> None:
        self.adapter = adapter
        self._metadata = ToolMetadata(
            name=self.tool_name,
            human_description="Create Lofted Form",
            llm_description=(
                "Sweep allowlisted cross-sections along a bounded path to make "
                "one owned mesh. Accepts no code, operators, modifiers, "
                "booleans, or filesystem paths."
            ),
            category=ToolCategory.OBJECTS, version="1.0.0",
            permission_level=PermissionLevel.WRITE,
            input_schema=LOFT_SCHEMA,
            output_schema={"type": "object"},
            examples=(ToolExample(
                "Tapered blade", {}, "Typed topology result"
            ),),
            tags=("geometry", "owned", "validated", "milestone15"),
            keywords=("loft", "profile", "sweep", "form"),
            estimated_execution_cost=.3, safe_to_parallelize=False,
            mutates_scene=True, requires_confirmation=True,
        )

    @property
    def metadata(self) -> ToolMetadata:
        return self._metadata

    def execute(self, **kwargs: Any) -> GeometryObjectResult:
        validate_loft_arguments(kwargs)
        if self.adapter is None:
            raise RuntimeError(f"{self.tool_name} has no Blender adapter")
        return self.adapter.create_lofted_form(**kwargs)


def build_loft_tools(adapter: LoftAdapter | None = None):
    return [CreateLoftedFormTool(adapter)]
