"""Eight allow-listed mutation tools for primitive-based design generation."""

from __future__ import annotations

from typing import Any, Protocol

from core.categories import ToolCategory
from core.design_models import (
    CameraData, LightData, MaterialAssignmentResult, MaterialData,
    ObjectMutationResult, color, finite, object_name, vector3,
)
from core.models import ToolExample
from core.tools.base import PermissionLevel, Tool, ToolMetadata


class DesignAdapter(Protocol):
    def create_primitive(self, **arguments: Any) -> ObjectMutationResult: ...
    def transform_object(self, **arguments: Any) -> ObjectMutationResult: ...
    def duplicate_object(self, **arguments: Any) -> ObjectMutationResult: ...
    def rename_object(self, **arguments: Any) -> ObjectMutationResult: ...
    def create_material(self, **arguments: Any) -> MaterialData: ...
    def assign_material(self, **arguments: Any) -> MaterialAssignmentResult: ...
    def create_light(self, **arguments: Any) -> LightData: ...
    def set_camera(self, **arguments: Any) -> CameraData: ...


V3 = {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}
NAME = {"type": "string", "minLength": 1, "maxLength": 63,
        "pattern": r"^[A-Za-z][A-Za-z0-9_ -]{0,62}$"}
TRANSFORM_OUTPUT = {
    "type": "object",
    "required": ["location", "rotation_degrees", "scale"],
    "properties": {
        "location": V3,
        "rotation_degrees": V3,
        "scale": V3,
    },
    "additionalProperties": False,
}
OBJECT_OUTPUT = {
    "type": "object",
    "required": ["name", "object_type", "transform"],
    "properties": {
        "name": {"type": "string"},
        "object_type": {"type": "string"},
        "transform": TRANSFORM_OUTPUT,
        "previous_transform": {"anyOf": [TRANSFORM_OUTPUT, {"type": "null"}]},
        "old_name": {"type": ["string", "null"]},
        "materials": {"type": "array", "items": {"type": "string"}},
        "source_object_name": {"type": ["string", "null"]},
    },
}
OUTPUT_SCHEMAS = {
    **{name: OBJECT_OUTPUT for name in (
        "create_primitive", "transform_object", "duplicate_object",
        "rename_object",
    )},
    "create_material": {
        "type": "object",
        "required": ["name", "base_color", "roughness", "metallic"],
    },
    "assign_material": {
        "type": "object",
        "required": ["object_name", "previous_material", "material_name"],
    },
    "create_light": {
        "type": "object",
        "required": ["name", "light_type", "transform", "energy", "color"],
    },
    "set_camera": {
        "type": "object",
        "required": ["name", "transform", "active", "created"],
    },
}


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required,
            "additionalProperties": False}


SCHEMAS = {
    "create_primitive": _schema({
        "primitive_type": {"type": "string", "enum": ["cube", "plane", "cylinder", "sphere"]},
        "name": NAME, "location": V3, "rotation_degrees": V3, "scale": V3,
    }, ["primitive_type", "name", "location", "rotation_degrees", "scale"]),
    "transform_object": {
        **_schema({
            "object_name": NAME, "location": V3,
            "rotation_degrees": V3, "scale": V3,
        }, ["object_name"]),
        "anyOf": [
            {"required": ["location"]},
            {"required": ["rotation_degrees"]},
            {"required": ["scale"]},
        ],
    },
    "duplicate_object": _schema({
        "source_object_name": NAME, "new_name": NAME, "location": V3,
        "rotation_degrees": V3, "scale": V3,
    }, ["source_object_name", "new_name"]),
    "rename_object": _schema({"object_name": NAME, "new_name": NAME},
                              ["object_name", "new_name"]),
    "create_material": _schema({
        "name": NAME, "base_color": {"type": "array", "items": {"type": "number"},
                                     "minItems": 4, "maxItems": 4},
        "roughness": {"type": "number", "minimum": 0, "maximum": 1},
        "metallic": {"type": "number", "minimum": 0, "maximum": 1},
    }, ["name", "base_color", "roughness", "metallic"]),
    "assign_material": _schema({"object_name": NAME, "material_name": NAME},
                                ["object_name", "material_name"]),
    "create_light": {
        **_schema({
        "name": NAME, "light_type": {"type": "string", "enum": ["POINT", "AREA", "SUN"]},
        "location": V3, "rotation_degrees": V3,
        "energy": {"type": "number", "minimum": 0},
        "color": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
        "size": {"type": "number", "exclusiveMinimum": 0},
        }, ["name", "light_type", "location", "rotation_degrees", "energy", "color"]),
        "allOf": [{"if": {"properties": {"light_type": {"const": "AREA"}}},
                   "then": {"required": ["size"]}}],
    },
    "set_camera": _schema({
        "name": NAME, "location": V3, "rotation_degrees": V3,
        "create_if_missing": {"type": "boolean"}, "make_active": {"type": "boolean"},
    }, ["name", "location", "rotation_degrees", "create_if_missing", "make_active"]),
}


def _validate_shape(name: str, arguments: dict[str, Any]) -> None:
    """Dependency-free strict checks so Blender does not need jsonschema."""
    schema = SCHEMAS[name]
    properties = schema["properties"]
    missing = set(schema.get("required", ())) - set(arguments)
    unknown = set(arguments) - set(properties)
    if missing:
        raise ValueError(f"Missing required arguments: {sorted(missing)}")
    if unknown:
        raise ValueError(f"Unknown arguments: {sorted(unknown)}")
    for key, value in arguments.items():
        spec = properties[key]
        if spec.get("type") == "string":
            if not isinstance(value, str):
                raise ValueError(f"{key} must be a string")
            if key in {"name", "object_name", "new_name",
                       "source_object_name", "material_name"}:
                object_name(value, key)
        elif spec.get("type") == "boolean" and not isinstance(value, bool):
            raise ValueError(f"{key} must be a boolean")
        if "enum" in spec and value not in spec["enum"]:
            raise ValueError(f"{key} must be one of {spec['enum']}")
    if name == "create_light" and arguments["light_type"] == "AREA" \
            and "size" not in arguments:
        raise ValueError("size is required for AREA lights")


class DesignTool(Tool[Any]):
    tool_name = ""
    category_value = ToolCategory.OBJECTS

    def __init__(self, adapter: DesignAdapter | None = None) -> None:
        self.adapter = adapter
        self._metadata = ToolMetadata(
            name=self.tool_name,
            human_description=self.tool_name.replace("_", " ").title(),
            llm_description=(
                f"Safely execute {self.tool_name} using validated allow-listed "
                "Blender operations. Never accepts Python or bpy code."
            ),
            category=self.category_value,
            version="1.0.0",
            permission_level=PermissionLevel.WRITE,
            input_schema=SCHEMAS[self.tool_name],
            output_schema=OUTPUT_SCHEMAS[self.tool_name],
            examples=(ToolExample(f"Use {self.tool_name}", {},
                                  "Typed mutation result"),),
            tags=("design", "mutation", "validated"),
            keywords=tuple(self.tool_name.split("_")),
            estimated_execution_cost=0.1,
            safe_to_parallelize=False,
            mutates_scene=True,
            requires_confirmation=True,
        )

    @property
    def metadata(self) -> ToolMetadata:
        return self._metadata

    def execute(self, **kwargs: Any) -> Any:
        _validate_shape(self.tool_name, kwargs)
        for key in ("location", "rotation_degrees"):
            if key in kwargs:
                vector3(kwargs[key], key)
        if "scale" in kwargs:
            vector3(kwargs["scale"], "scale", positive=True)
        if self.tool_name == "transform_object" and not any(
            key in kwargs for key in ("location", "rotation_degrees", "scale")
        ):
            raise ValueError("At least one transform field must be supplied")
        if "base_color" in kwargs:
            color(kwargs["base_color"], "base_color", alpha=True)
        if self.tool_name == "create_light":
            color(kwargs["color"], "color", alpha=False)
            finite(kwargs["energy"], "energy", minimum=0.0)
            if "size" in kwargs:
                if finite(kwargs["size"], "size") <= 0:
                    raise ValueError("size must be strictly positive")
        for key in ("roughness", "metallic"):
            if key in kwargs:
                finite(kwargs[key], key, minimum=0.0, maximum=1.0)
        if self.adapter is None:
            raise RuntimeError(f"{self.tool_name} has no Blender adapter")
        return getattr(self.adapter, self.tool_name)(**kwargs)


class CreatePrimitiveTool(DesignTool): tool_name = "create_primitive"
class TransformObjectTool(DesignTool): tool_name = "transform_object"
class DuplicateObjectTool(DesignTool): tool_name = "duplicate_object"
class RenameObjectTool(DesignTool): tool_name = "rename_object"
class CreateMaterialTool(DesignTool):
    tool_name = "create_material"; category_value = ToolCategory.MATERIALS
class AssignMaterialTool(DesignTool):
    tool_name = "assign_material"; category_value = ToolCategory.MATERIALS
class CreateLightTool(DesignTool):
    tool_name = "create_light"; category_value = ToolCategory.LIGHTING
class SetCameraTool(DesignTool):
    tool_name = "set_camera"; category_value = ToolCategory.CAMERA


def build_design_tools(adapter: DesignAdapter | None = None) -> list[DesignTool]:
    return [cls(adapter) for cls in (
        CreatePrimitiveTool, TransformObjectTool, DuplicateObjectTool,
        RenameObjectTool, CreateMaterialTool, AssignMaterialTool,
        CreateLightTool, SetCameraTool,
    )]
