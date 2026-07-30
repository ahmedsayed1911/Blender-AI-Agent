"""
JSON validation helpers for MCP tool payloads.

Validation wraps the **canonical** :mod:`core.models` types. Schema
classes remain for strict structural checks at the MCP boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Sequence

from core.models import ObjectInfo, SceneInfoData
from core.serialization import vector3_to_list
from core.types import JSONDict, Vector3


def is_number(value: Any) -> bool:
    """Return True if value is an int or float (bool excluded)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_vector3(value: Any) -> bool:
    """Return True if value is a sequence of three numbers."""
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return False
    return all(is_number(v) for v in value)


def coerce_vector3(value: Sequence[Any]) -> Vector3:
    """Coerce a 3-length sequence to a float triple."""
    return (float(value[0]), float(value[1]), float(value[2]))


@dataclass(frozen=True, slots=True)
class ObjectInfoSchema:
    """
    Validated object snapshot.

    Internally converts to/from canonical :class:`~core.models.ObjectInfo`.
    """

    name: str
    type: str
    location: Vector3
    rotation: Vector3
    scale: Vector3
    selected: bool
    collection: str
    visibility: bool

    def to_dict(self) -> JSONDict:
        """Serialize to a JSON-friendly dictionary."""
        return {
            "name": self.name,
            "type": self.type,
            "location": vector3_to_list(self.location),
            "rotation": vector3_to_list(self.rotation),
            "scale": vector3_to_list(self.scale),
            "selected": self.selected,
            "collection": self.collection,
            "visibility": self.visibility,
        }

    def to_model(self) -> ObjectInfo:
        """Convert to the canonical domain model."""
        return ObjectInfo(
            name=self.name,
            type=self.type,
            location=self.location,
            rotation=self.rotation,
            scale=self.scale,
            selected=self.selected,
            collection=self.collection,
            visibility=self.visibility,
        )

    @classmethod
    def from_model(cls, model: ObjectInfo) -> ObjectInfoSchema:
        """Build a schema instance from a canonical model."""
        return cls(
            name=model.name,
            type=model.type,
            location=model.location,
            rotation=model.rotation,
            scale=model.scale,
            selected=model.selected,
            collection=model.collection,
            visibility=model.visibility,
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ObjectInfoSchema:
        """
        Parse and validate an object dictionary.

        Raises:
            ValueError: If required fields are missing or mistyped.
        """
        required = (
            "name",
            "type",
            "location",
            "rotation",
            "scale",
            "selected",
            "collection",
            "visibility",
        )
        missing = [key for key in required if key not in data]
        if missing:
            raise ValueError(f"ObjectInfo missing fields: {missing}")

        for vec_key in ("location", "rotation", "scale"):
            if not is_vector3(data[vec_key]):
                raise ValueError(
                    f"ObjectInfo.{vec_key} must be a list/tuple of 3 numbers"
                )

        return cls(
            name=str(data["name"]),
            type=str(data["type"]),
            location=coerce_vector3(data["location"]),
            rotation=coerce_vector3(data["rotation"]),
            scale=coerce_vector3(data["scale"]),
            selected=bool(data["selected"]),
            collection=str(data["collection"]),
            visibility=bool(data["visibility"]),
        )


@dataclass(frozen=True, slots=True)
class SceneInfoSchema:
    """Validated scene snapshot aligned with canonical SceneInfoData."""

    scene_name: str
    objects: List[ObjectInfoSchema]

    def to_dict(self) -> JSONDict:
        """Serialize to a JSON-friendly dictionary."""
        return {
            "scene_name": self.scene_name,
            "objects": [obj.to_dict() for obj in self.objects],
        }

    def to_model(self) -> SceneInfoData:
        """Convert to the canonical domain model."""
        return SceneInfoData(
            scene_name=self.scene_name,
            objects=[obj.to_model() for obj in self.objects],
        )

    @classmethod
    def from_model(cls, model: SceneInfoData) -> SceneInfoSchema:
        """Build a schema instance from a canonical model."""
        return cls(
            scene_name=model.scene_name,
            objects=[ObjectInfoSchema.from_model(o) for o in model.objects],
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SceneInfoSchema:
        """
        Parse and validate a scene-info dictionary.

        Accepts ``scene_name`` (preferred) or legacy ``name``.
        """
        if "scene_name" not in data and "name" not in data:
            raise ValueError("SceneInfo requires 'scene_name'")
        if "objects" not in data:
            raise ValueError("SceneInfo requires 'objects'")
        if not isinstance(data["objects"], list):
            raise ValueError("SceneInfo.objects must be a list")

        scene_name = str(data.get("scene_name", data.get("name", "")))
        objects = [ObjectInfoSchema.from_dict(item) for item in data["objects"]]
        return cls(scene_name=scene_name, objects=objects)


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """
    Declarative MCP tool specification (legacy compatibility).

    Prefer :class:`~core.models.ToolDescriptor` / tool metadata for new code.
    """

    name: str
    description: str
    input_schema: JSONDict
    output_description: str


# ---------------------------------------------------------------------------
# Canonical tool specs derived from SceneInfoTool metadata when available
# ---------------------------------------------------------------------------

def _scene_info_tool_spec() -> ToolSpec:
    from core.tools.scene_info import SceneInfoTool

    meta = SceneInfoTool().metadata
    return ToolSpec(
        name=meta.name,
        description=meta.llm_description,
        input_schema=dict(meta.input_schema),
        output_description=(
            "JSON object with keys 'scene_name' (string) and 'objects' "
            "(array of object snapshots)."
        ),
    )


SCENE_INFO_TOOL_SPEC = _scene_info_tool_spec()


def list_tool_specs() -> List[ToolSpec]:
    """Return legacy tool specs (backward compatible)."""
    return [SCENE_INFO_TOOL_SPEC]


def validate_scene_info_payload(data: Mapping[str, Any]) -> SceneInfoSchema:
    """
    Validate a scene_info payload and return a typed schema instance.

    Raises:
        ValueError: On structural or type errors.
    """
    return SceneInfoSchema.from_dict(data)
