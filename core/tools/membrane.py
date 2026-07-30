"""Controlled membrane panel: a bounded planar shell between semantic struts.

Swept cross-sections cannot express a surface spanning between struts, which
is why wings, sails, and fins read as disconnected sticks. This tool builds
one thin owned shell from an explicit bounded outline using a fixed
triangulation policy (a fan from the centroid on each face plus quad side
walls). It is generic -- dragon wings, bat wings, sails, fins, and mechanical
membrane panels all use it.

It accepts no code, operators, BMesh access, expressions, or filesystem paths.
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

MIN_OUTLINE_POINTS = 3
MAX_OUTLINE_POINTS = 16
MAX_THICKNESS = 2.0
MAX_EXTENT = 40.0

MEMBRANE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        *OWNERSHIP, "name", "outline", "thickness", "smooth", "material_role",
    ],
    "properties": {
        **OWNERSHIP,
        "name": NAME,
        "outline": {
            "type": "array", "items": V3,
            "minItems": MIN_OUTLINE_POINTS, "maxItems": MAX_OUTLINE_POINTS,
        },
        "thickness": {
            "type": "number", "minimum": .001, "maximum": MAX_THICKNESS,
        },
        "smooth": {"type": "boolean"},
        "material_role": NAME,
    },
}


class MembraneAdapter(Protocol):
    def create_membrane_panel(self, **arguments) -> GeometryObjectResult: ...


def validate_membrane_arguments(arguments: dict[str, Any]) -> None:
    missing = set(MEMBRANE_SCHEMA["required"]) - set(arguments)
    unknown = set(arguments) - set(MEMBRANE_SCHEMA["properties"])
    if missing:
        raise ValueError(f"Missing required arguments: {sorted(missing)}")
    if unknown:
        raise ValueError(f"Unknown arguments: {sorted(unknown)}")
    for field in (*OWNERSHIP, "name", "material_role"):
        object_name(arguments[field], field)

    outline = arguments["outline"]
    if not isinstance(outline, list) \
            or not MIN_OUTLINE_POINTS <= len(outline) <= MAX_OUTLINE_POINTS:
        raise ValueError(
            f"outline requires {MIN_OUTLINE_POINTS}..{MAX_OUTLINE_POINTS} points"
        )
    seen = []
    for point in outline:
        current = vector3(point, "outline point")
        if any(abs(value) > MAX_EXTENT for value in current):
            raise ValueError("outline point exceeds the safe extent")
        if current in seen:
            raise ValueError("outline contains duplicate points")
        seen.append(current)

    # A degenerate outline would produce a zero-area shell.
    spans = [
        max(point[axis] for point in seen) - min(point[axis] for point in seen)
        for axis in range(3)
    ]
    if sum(1 for span in spans if span > 1e-4) < 2:
        raise ValueError("outline is degenerate and encloses no area")

    finite(arguments["thickness"], "thickness",
           minimum=.001, maximum=MAX_THICKNESS)
    if not isinstance(arguments["smooth"], bool):
        raise ValueError("smooth must be a boolean")


class CreateMembranePanelTool(Tool[GeometryObjectResult]):
    tool_name = "create_membrane_panel"

    def __init__(self, adapter: MembraneAdapter | None = None) -> None:
        self.adapter = adapter
        self._metadata = ToolMetadata(
            name=self.tool_name,
            human_description="Create Membrane Panel",
            llm_description=(
                "Build one thin owned shell from a bounded outline using a "
                "fixed triangulation. Accepts no code, operators, BMesh, "
                "modifiers, or filesystem paths."
            ),
            category=ToolCategory.OBJECTS, version="1.0.0",
            permission_level=PermissionLevel.WRITE,
            input_schema=MEMBRANE_SCHEMA,
            output_schema={"type": "object"},
            examples=(ToolExample(
                "Wing membrane", {}, "Typed topology result"
            ),),
            tags=("geometry", "owned", "validated", "milestone15"),
            keywords=("membrane", "panel", "surface", "wing"),
            estimated_execution_cost=.2, safe_to_parallelize=False,
            mutates_scene=True, requires_confirmation=True,
        )

    @property
    def metadata(self) -> ToolMetadata:
        return self._metadata

    def execute(self, **kwargs: Any) -> GeometryObjectResult:
        validate_membrane_arguments(kwargs)
        if self.adapter is None:
            raise RuntimeError(f"{self.tool_name} has no Blender adapter")
        return self.adapter.create_membrane_panel(**kwargs)


def build_membrane_tools(adapter: MembraneAdapter | None = None):
    return [CreateMembranePanelTool(adapter)]
