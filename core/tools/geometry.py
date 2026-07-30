"""Minimal controlled geometry Tool set for owned procedural subjects."""

from __future__ import annotations

import math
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
PROFILES = [
    "circular", "elliptical", "rounded_rectangular",
    "tapered_rectangular", "truncated_conical",
]


def _schema(properties, required):
    return {"type": "object", "properties": properties, "required": required,
            "additionalProperties": False}


GEOMETRY_SCHEMAS = {
    "create_profiled_segment": _schema({
        **OWNERSHIP, "name": NAME, "start": V3, "end": V3,
        "start_dimensions": V3 | {"minItems": 2, "maxItems": 2},
        "end_dimensions": V3 | {"minItems": 2, "maxItems": 2},
        "profile": {"type": "string", "enum": PROFILES},
        "sides": {"type": "integer", "minimum": 8, "maximum": 32},
        "curvature": V3,
        "twist_degrees": {"type": "number", "minimum": -180, "maximum": 180},
        "capped": {"type": "boolean"}, "smooth": {"type": "boolean"},
        "material_role": NAME,
    }, [*OWNERSHIP, "name", "start", "end", "start_dimensions",
        "end_dimensions", "profile", "sides", "curvature", "twist_degrees",
        "capped", "smooth", "material_role"]),
    "create_polyline_tube": _schema({
        **OWNERSHIP, "name": NAME,
        "points": {"type": "array", "items": V3, "minItems": 2, "maxItems": 16},
        "radii": {"type": "array", "items": {"type": "number"},
                  "minItems": 2, "maxItems": 16},
        "profile": {"type": "string", "enum": ["circular", "elliptical"]},
        "sides": {"type": "integer", "minimum": 8, "maximum": 32},
        "capped": {"type": "boolean"}, "smooth": {"type": "boolean"},
        "material_role": NAME,
    }, [*OWNERSHIP, "name", "points", "radii", "profile", "sides",
        "capped", "smooth", "material_role"]),
    "create_lathed_profile": _schema({
        **OWNERSHIP, "name": NAME,
        "profile_points": {
            "type": "array",
            "items": {"type": "array", "items": {"type": "number"},
                      "minItems": 2, "maxItems": 2},
            "minItems": 3, "maxItems": 16,
        },
        "axis": {"type": "string", "enum": ["X", "Y", "Z"]},
        "segments": {"type": "integer", "minimum": 12, "maximum": 64},
        "capped": {"type": "boolean"}, "smooth": {"type": "boolean"},
        "location": V3, "rotation_degrees": V3, "material_role": NAME,
    }, [*OWNERSHIP, "name", "profile_points", "axis", "segments",
        "capped", "smooth", "location", "rotation_degrees", "material_role"]),
}


class GeometryAdapter(Protocol):
    def create_profiled_segment(self, **arguments) -> GeometryObjectResult: ...
    def create_polyline_tube(self, **arguments) -> GeometryObjectResult: ...
    def create_lathed_profile(self, **arguments) -> GeometryObjectResult: ...


def _validate_common(name: str, arguments: dict[str, Any]):
    schema = GEOMETRY_SCHEMAS[name]
    missing = set(schema["required"]) - set(arguments)
    unknown = set(arguments) - set(schema["properties"])
    if missing:
        raise ValueError(f"Missing required arguments: {sorted(missing)}")
    if unknown:
        raise ValueError(f"Unknown arguments: {sorted(unknown)}")
    for field in (*OWNERSHIP, "name", "material_role"):
        object_name(arguments[field], field)
    if name == "create_profiled_segment":
        start, end = vector3(arguments["start"], "start"), vector3(arguments["end"], "end")
        if sum((end[i]-start[i])**2 for i in range(3)) <= 1e-10:
            raise ValueError("profiled segment length must be non-zero")
        for field in ("start_dimensions", "end_dimensions"):
            value = arguments[field]
            if not isinstance(value, list) or len(value) != 2:
                raise ValueError(f"{field} requires exactly two values")
            for item in value:
                finite(item, field, minimum=.001, maximum=10)
        vector3(arguments["curvature"], "curvature")
        finite(arguments["twist_degrees"], "twist_degrees",
               minimum=-180, maximum=180)
    elif name == "create_polyline_tube":
        points, radii = arguments["points"], arguments["radii"]
        if not 2 <= len(points) <= 16 or len(points) != len(radii):
            raise ValueError("points and radii require equal lengths from 2 to 16")
        previous = None
        for point in points:
            current = vector3(point, "point")
            if previous == current:
                raise ValueError("polyline contains coincident consecutive points")
            previous = current
        for radius in radii:
            finite(radius, "radius", minimum=.001, maximum=2)
    else:
        points = arguments["profile_points"]
        if not 3 <= len(points) <= 16:
            raise ValueError("profile_points requires 3..16 points")
        last_z = None
        for point in points:
            if not isinstance(point, list) or len(point) != 2:
                raise ValueError("profile points require [radius, height]")
            radius = finite(point[0], "profile radius", minimum=0, maximum=10)
            height = finite(point[1], "profile height", minimum=-10, maximum=10)
            if last_z is not None and height <= last_z:
                raise ValueError("lathe profile must have strictly increasing heights")
            last_z = height
        vector3(arguments["location"], "location")
        vector3(arguments["rotation_degrees"], "rotation_degrees")
    sides = arguments.get("sides", arguments.get("segments"))
    if isinstance(sides, bool) or not isinstance(sides, int):
        raise ValueError("segment count must be an integer")
    if arguments["profile"] not in PROFILES if "profile" in arguments else False:
        raise ValueError("unsupported profile")


class GeometryTool(Tool[GeometryObjectResult]):
    tool_name = ""

    def __init__(self, adapter: GeometryAdapter | None = None):
        self.adapter = adapter
        self._metadata = ToolMetadata(
            name=self.tool_name,
            human_description=self.tool_name.replace("_", " ").title(),
            llm_description=(
                "Create one bounded owned procedural mesh. Accepts no code, "
                "operators, arbitrary modifiers, joins, or booleans."
            ),
            category=ToolCategory.OBJECTS, version="1.0.0",
            permission_level=PermissionLevel.WRITE,
            input_schema=GEOMETRY_SCHEMAS[self.tool_name],
            output_schema={"type": "object"},
            examples=(ToolExample("Owned geometry", {}, "Typed topology result"),),
            tags=("geometry", "owned", "validated", "milestone11"),
            keywords=tuple(self.tool_name.split("_")),
            estimated_execution_cost=.25, safe_to_parallelize=False,
            mutates_scene=True, requires_confirmation=True,
        )

    @property
    def metadata(self): return self._metadata

    def execute(self, **kwargs):
        _validate_common(self.tool_name, kwargs)
        if self.adapter is None:
            raise RuntimeError(f"{self.tool_name} has no Blender adapter")
        return getattr(self.adapter, self.tool_name)(**kwargs)


class CreateProfiledSegmentTool(GeometryTool):
    tool_name = "create_profiled_segment"


class CreatePolylineTubeTool(GeometryTool):
    tool_name = "create_polyline_tube"


class CreateLathedProfileTool(GeometryTool):
    tool_name = "create_lathed_profile"


def build_geometry_tools(adapter=None):
    return [item(adapter) for item in (
        CreateProfiledSegmentTool, CreatePolylineTubeTool,
        CreateLathedProfileTool,
    )]
