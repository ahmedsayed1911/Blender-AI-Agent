"""Seven allow-listed visual quality, organization, and preview tools."""

from __future__ import annotations

import re
from typing import Any, Protocol

from core.categories import ToolCategory
from core.design_models import finite, object_name, vector3
from core.models import ToolExample
from core.export_models import GLBExportResult
from core.tools.base import PermissionLevel, Tool, ToolMetadata
from core.visual_models import (
    CameraAimResult,
    CameraFramingData,
    CollectionData,
    CollectionMoveResult,
    ModifierResult,
    ProceduralModifierResult,
    RenderConfigurationResult,
    RenderPreviewResult,
    ShadingResult,
)

V3 = {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}
NAME = {"type": "string", "minLength": 1, "maxLength": 63,
        "pattern": r"^[A-Za-z][A-Za-z0-9_ -]{0,62}$"}
OUTPUT_NAME = {"type": "string", "minLength": 1, "maxLength": 64,
               "pattern": r"^[A-Za-z][A-Za-z0-9_-]{0,63}$"}


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required,
            "additionalProperties": False}


VISUAL_SCHEMAS = {
    "create_tapered_segment": _schema({
        "name": NAME, "plan_id": NAME, "start": V3, "end": V3,
        "start_radius": {"type": "number", "exclusiveMinimum": 0, "maximum": 2},
        "end_radius": {"type": "number", "exclusiveMinimum": 0, "maximum": 2},
        "segments": {"type": "integer", "minimum": 8, "maximum": 32},
        "capped": {"type": "boolean"}, "smooth": {"type": "boolean"},
    }, ["name", "plan_id", "start", "end", "start_radius", "end_radius",
        "segments", "capped", "smooth"]),
    "add_controlled_subdivision": _schema({
        "object_name": NAME, "plan_id": NAME,
        "levels": {"type": "integer", "minimum": 1, "maximum": 2},
        "render_levels": {"type": "integer", "minimum": 1, "maximum": 2},
        "modifier_name": NAME,
    }, ["object_name", "plan_id", "levels", "render_levels", "modifier_name"]),
    "add_bevel_modifier": _schema({
        "object_name": NAME,
        "width": {"type": "number", "exclusiveMinimum": 0},
        "segments": {"type": "integer", "minimum": 1, "maximum": 8},
        "limit_method": {"type": "string", "enum": ["ANGLE", "NONE"]},
        "angle_degrees": {"type": "number", "minimum": 0, "maximum": 180},
        "modifier_name": NAME,
    }, ["object_name", "width", "segments", "limit_method",
        "angle_degrees", "modifier_name"]),
    "set_smooth_shading": _schema({
        "object_name": NAME, "smooth": {"type": "boolean"},
    }, ["object_name", "smooth"]),
    "create_collection": _schema({
        "name": NAME,
        "parent_collection": {"anyOf": [NAME, {"type": "null"}]},
    }, ["name", "parent_collection"]),
    "move_to_collection": _schema({
        "object_name": NAME, "collection_name": NAME,
        "unlink_from_other_collections": {"type": "boolean"},
    }, ["object_name", "collection_name", "unlink_from_other_collections"]),
    "aim_camera_at": {
        **_schema({
            "camera_name": NAME,
            "target_object_name": {"anyOf": [NAME, {"type": "null"}]},
            "target_location": {"anyOf": [V3, {"type": "null"}]},
            "roll_degrees": {"type": "number", "minimum": -180, "maximum": 180},
        }, ["camera_name", "target_object_name", "target_location", "roll_degrees"]),
        "oneOf": [
            {"properties": {"target_object_name": {"type": "string"},
                            "target_location": {"type": "null"}}},
            {"properties": {"target_object_name": {"type": "null"},
                            "target_location": V3}},
        ],
    },
    "frame_camera_on_objects": _schema({
        "camera_name": NAME,
        "object_names": {
            "type": "array", "items": NAME, "minItems": 1, "maxItems": 64,
            "uniqueItems": True,
        },
        "margin": {"type": "number", "minimum": 1.0, "maximum": 3.0},
        "view_direction": {"anyOf": [V3, {"type": "null"}]},
    }, ["camera_name", "object_names", "margin", "view_direction"]),
    "configure_render": _schema({
        "engine": {"type": "string", "enum": ["BLENDER_EEVEE_NEXT"]},
        "resolution_x": {"type": "integer", "minimum": 64, "maximum": 2048},
        "resolution_y": {"type": "integer", "minimum": 64, "maximum": 2048},
        "resolution_percentage": {"type": "integer", "minimum": 1, "maximum": 100},
        "samples": {"type": "integer", "minimum": 1, "maximum": 128},
        "transparent_background": {"type": "boolean"},
        "file_format": {"type": "string", "enum": ["PNG"]},
    }, ["engine", "resolution_x", "resolution_y", "resolution_percentage",
        "samples", "transparent_background", "file_format"]),
    "render_preview": _schema({
        "output_name": OUTPUT_NAME,
        "overwrite": {"type": "boolean"},
        "diagnostic_mode": {"type": "boolean"},
    }, ["output_name", "overwrite", "diagnostic_mode"]),
    "export_glb": _schema({
        "output_name": OUTPUT_NAME, "plan_id": NAME,
        "include_animations": {"type": "boolean"},
        "animation_name": {"type": "string", "maxLength": 40,
                           "pattern": r"^[A-Za-z0-9_-]{0,40}$"},
        "object_names": {
            "type": "array", "items": NAME, "minItems": 1,
            # Refined objects legitimately own more meshes than a blockout;
            # the cap stays below the refinement feature ceiling (220).
            "maxItems": 220, "uniqueItems": True,
        },
        "include_materials": {"type": "boolean"},
        "include_cameras": {"type": "boolean", "const": False},
        "include_lights": {"type": "boolean", "const": False},
        "apply_transforms": {"type": "boolean"},
    }, ["output_name", "plan_id", "object_names", "include_materials",
        "include_cameras", "include_lights", "apply_transforms"]),
}

OUTPUT_SCHEMAS = {
    name: {"type": "object"} for name in VISUAL_SCHEMAS
}


class VisualAdapter(Protocol):
    def create_tapered_segment(self, **arguments: Any) -> Any: ...
    def add_controlled_subdivision(
        self, **arguments: Any
    ) -> ProceduralModifierResult: ...
    def add_bevel_modifier(self, **arguments: Any) -> ModifierResult: ...
    def set_smooth_shading(self, **arguments: Any) -> ShadingResult: ...
    def create_collection(self, **arguments: Any) -> CollectionData: ...
    def move_to_collection(self, **arguments: Any) -> CollectionMoveResult: ...
    def aim_camera_at(self, **arguments: Any) -> CameraAimResult: ...
    def frame_camera_on_objects(self, **arguments: Any) -> CameraFramingData: ...
    def configure_render(self, **arguments: Any) -> RenderConfigurationResult: ...
    def render_preview(self, **arguments: Any) -> RenderPreviewResult: ...
    def export_glb(self, **arguments: Any) -> GLBExportResult: ...


def _strict_shape(tool_name: str, arguments: dict[str, Any]) -> None:
    schema = VISUAL_SCHEMAS[tool_name]
    properties = schema["properties"]
    missing = set(schema["required"]) - set(arguments)
    unknown = set(arguments) - set(properties)
    if missing:
        raise ValueError(f"Missing required arguments: {sorted(missing)}")
    if unknown:
        raise ValueError(f"Unknown arguments: {sorted(unknown)}")
    for key, value in arguments.items():
        spec = properties[key]
        if key in {"object_name", "modifier_name", "name", "plan_id", "collection_name",
                   "camera_name"}:
            object_name(value, key)
        if key == "parent_collection" and value is not None:
            object_name(value, key)
        if key == "target_object_name" and value is not None:
            object_name(value, key)
        if spec.get("type") == "boolean" and not isinstance(value, bool):
            raise ValueError(f"{key} must be a boolean")
        if "enum" in spec and value not in spec["enum"]:
            raise ValueError(f"{key} must be one of {spec['enum']}")


class VisualTool(Tool[Any]):
    tool_name = ""
    category_value = ToolCategory.OBJECTS

    def __init__(self, adapter: VisualAdapter | None = None, *,
                 bevel_max_width: float = 1.0,
                 bevel_max_segments: int = 8,
                 render_max_width: int = 2048,
                 render_max_height: int = 2048,
                 render_max_samples: int = 128) -> None:
        self.adapter = adapter
        self.limits = {
            "bevel_width": bevel_max_width,
            "bevel_segments": bevel_max_segments,
            "render_width": render_max_width,
            "render_height": render_max_height,
            "render_samples": render_max_samples,
        }
        is_output = self.tool_name in {"render_preview", "export_glb"}
        self._metadata = ToolMetadata(
            name=self.tool_name,
            human_description=self.tool_name.replace("_", " ").title(),
            llm_description=(
                f"Safely execute {self.tool_name} with strict allowlists. "
                "Never accepts source code, arbitrary bpy, or arbitrary paths."
            ),
            category=self.category_value,
            version="2.0.0",
            permission_level=PermissionLevel.WRITE,
            input_schema=VISUAL_SCHEMAS[self.tool_name],
            output_schema=OUTPUT_SCHEMAS[self.tool_name],
            examples=(ToolExample(f"Use {self.tool_name}", {}, "Typed result"),),
            tags=("visual", "phase2", "validated",
                  "file-output" if is_output else "scene-mutation"),
            keywords=tuple(self.tool_name.split("_")),
            estimated_execution_cost=0.4 if is_output else 0.1,
            safe_to_parallelize=False,
            mutates_scene=self.tool_name != "export_glb",
            requires_confirmation=True,
        )

    @property
    def metadata(self) -> ToolMetadata:
        return self._metadata

    def execute(self, **kwargs: Any) -> Any:
        _strict_shape(self.tool_name, kwargs)
        if self.tool_name == "add_bevel_modifier":
            width = finite(kwargs["width"], "width")
            if width <= 0 or width > self.limits["bevel_width"]:
                raise ValueError(
                    f"width must be > 0 and <= {self.limits['bevel_width']}"
                )
            segments = kwargs["segments"]
            if isinstance(segments, bool) or not isinstance(segments, int) \
                    or not 1 <= segments <= self.limits["bevel_segments"]:
                raise ValueError("segments is outside the configured safe range")
            finite(kwargs["angle_degrees"], "angle_degrees",
                   minimum=0, maximum=180)
        elif self.tool_name == "aim_camera_at":
            object_target = kwargs["target_object_name"]
            location_target = kwargs["target_location"]
            if (object_target is None) == (location_target is None):
                raise ValueError("Exactly one camera target mode is required")
            if location_target is not None:
                vector3(location_target, "target_location")
            finite(kwargs["roll_degrees"], "roll_degrees",
                   minimum=-180, maximum=180)
        elif self.tool_name == "frame_camera_on_objects":
            names = kwargs["object_names"]
            if not isinstance(names, list) or not names or len(names) > 64:
                raise ValueError("object_names must contain 1..64 names")
            if len(names) != len(set(names)):
                raise ValueError("object_names must be unique")
            for name in names:
                object_name(name, "object_names item")
            finite(kwargs["margin"], "margin", minimum=1, maximum=3)
            if kwargs["view_direction"] is not None:
                direction = vector3(kwargs["view_direction"], "view_direction")
                if sum(v * v for v in direction) <= 1e-12:
                    raise ValueError("view_direction cannot be zero")
        elif self.tool_name == "configure_render":
            for key in ("resolution_x", "resolution_y", "resolution_percentage",
                        "samples"):
                if isinstance(kwargs[key], bool) or not isinstance(kwargs[key], int):
                    raise ValueError(f"{key} must be an integer")
            if kwargs["resolution_x"] > self.limits["render_width"] \
                    or kwargs["resolution_y"] > self.limits["render_height"] \
                    or kwargs["samples"] > self.limits["render_samples"] \
                    or kwargs["resolution_x"] < 64 \
                    or kwargs["resolution_y"] < 64 \
                    or not 1 <= kwargs["resolution_percentage"] <= 100 \
                    or kwargs["samples"] < 1:
                raise ValueError("Render configuration exceeds configured limits")
        elif self.tool_name == "render_preview":
            if not isinstance(kwargs["output_name"], str) or not re.fullmatch(
                r"[A-Za-z][A-Za-z0-9_-]{0,63}", kwargs["output_name"]
            ):
                raise ValueError("output_name must be a safe filename stem")
        elif self.tool_name == "export_glb":
            if not re.fullmatch(
                r"[A-Za-z][A-Za-z0-9_-]{0,63}", kwargs["output_name"]
            ):
                raise ValueError("output_name must be a safe filename stem")
            object_name(kwargs["plan_id"], "plan_id")
            names = kwargs["object_names"]
            if not isinstance(names, list) or not names or len(names) > 220 \
                    or len(names) != len(set(names)):
                raise ValueError("object_names must contain 1..220 unique names")
            for name in names: object_name(name, "object_names item")
            if kwargs["include_cameras"] or kwargs["include_lights"]:
                raise ValueError("Cameras and lights are excluded in this milestone")
        elif self.tool_name == "create_tapered_segment":
            vector3(kwargs["start"], "start")
            vector3(kwargs["end"], "end")
            if kwargs["start"] == kwargs["end"]:
                raise ValueError("segment start and end must differ")
            for key in ("start_radius", "end_radius"):
                finite(kwargs[key], key, minimum=.001, maximum=2)
            if isinstance(kwargs["segments"], bool) or not isinstance(
                kwargs["segments"], int
            ) or not 8 <= kwargs["segments"] <= 32:
                raise ValueError("segments must be an integer from 8 to 32")
        elif self.tool_name == "add_controlled_subdivision":
            for key in ("levels", "render_levels"):
                if isinstance(kwargs[key], bool) or not isinstance(
                    kwargs[key], int
                ) or not 1 <= kwargs[key] <= 2:
                    raise ValueError(f"{key} must be 1 or 2")
        if self.adapter is None:
            raise RuntimeError(f"{self.tool_name} has no Blender adapter")
        return getattr(self.adapter, self.tool_name)(**kwargs)


class AddBevelModifierTool(VisualTool): tool_name = "add_bevel_modifier"
class CreateTaperedSegmentTool(VisualTool):
    tool_name = "create_tapered_segment"
class AddControlledSubdivisionTool(VisualTool):
    tool_name = "add_controlled_subdivision"
class SetSmoothShadingTool(VisualTool): tool_name = "set_smooth_shading"
class CreateCollectionTool(VisualTool):
    tool_name = "create_collection"; category_value = ToolCategory.SCENE
class MoveToCollectionTool(VisualTool):
    tool_name = "move_to_collection"; category_value = ToolCategory.SCENE
class AimCameraAtTool(VisualTool):
    tool_name = "aim_camera_at"; category_value = ToolCategory.CAMERA
class FrameCameraOnObjectsTool(VisualTool):
    tool_name = "frame_camera_on_objects"; category_value = ToolCategory.CAMERA
class ConfigureRenderTool(VisualTool):
    tool_name = "configure_render"; category_value = ToolCategory.RENDERING
class RenderPreviewTool(VisualTool):
    tool_name = "render_preview"; category_value = ToolCategory.RENDERING
class ExportGLBTool(VisualTool):
    tool_name = "export_glb"; category_value = ToolCategory.RENDERING


def build_visual_tools(adapter: VisualAdapter | None = None, **limits: Any):
    return [cls(adapter, **limits) for cls in (
        CreateTaperedSegmentTool, AddControlledSubdivisionTool,
        AddBevelModifierTool, SetSmoothShadingTool, CreateCollectionTool,
        MoveToCollectionTool, AimCameraAtTool, FrameCameraOnObjectsTool,
        ConfigureRenderTool,
        RenderPreviewTool, ExportGLBTool,
    )]
