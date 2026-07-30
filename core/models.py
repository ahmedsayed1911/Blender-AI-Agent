"""
Canonical data models for Blender AI Agent.

These dataclasses are the **single source of truth** for scene snapshots
and tool result envelopes. Every package (add-on, MCP server, tests)
must import from here — do not re-define ObjectInfo / SceneInfoData elsewhere.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Generic, List, Optional, TypeVar

from core.serialization import to_json_compatible, vector3_to_list
from core.types import JSONDict, ObjectType, Vector3

ResultDataT = TypeVar("ResultDataT")


@dataclass(frozen=True, slots=True)
class ObjectInfo:
    """
    Snapshot of a single Blender object.

    Attributes:
        name: Object name in the Blender data-block sense.
        type: Blender object type string (e.g. ``MESH``, ``LIGHT``).
        location: World-space location (x, y, z).
        rotation: Euler rotation in radians (x, y, z).
        scale: Local scale (x, y, z).
        selected: Whether the object is selected in the active view layer.
        collection: Name of the first collection that contains the object,
            or an empty string if none.
        visibility: Whether the object is visible in the viewport.
    """

    name: str
    type: ObjectType
    location: Vector3
    rotation: Vector3
    scale: Vector3
    selected: bool
    collection: str
    visibility: bool

    def to_dict(self) -> JSONDict:
        """Return a JSON-serializable dictionary representation."""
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

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ObjectInfo:
        """Build an :class:`ObjectInfo` from a plain dictionary."""
        loc = data.get("location", (0.0, 0.0, 0.0))
        rot = data.get("rotation", (0.0, 0.0, 0.0))
        scl = data.get("scale", (1.0, 1.0, 1.0))
        return cls(
            name=str(data["name"]),
            type=str(data.get("type", "UNKNOWN")),
            location=(float(loc[0]), float(loc[1]), float(loc[2])),
            rotation=(float(rot[0]), float(rot[1]), float(rot[2])),
            scale=(float(scl[0]), float(scl[1]), float(scl[2])),
            selected=bool(data.get("selected", False)),
            collection=str(data.get("collection", "")),
            visibility=bool(data.get("visibility", True)),
        )


@dataclass(frozen=True, slots=True)
class SceneInfoData:
    """
    Snapshot of the active Blender scene.

    Attributes:
        scene_name: Name of the active scene.
        objects: Ordered list of object snapshots in the scene.
    """

    scene_name: str
    objects: List[ObjectInfo] = field(default_factory=list)

    def to_dict(self) -> JSONDict:
        """Return a JSON-serializable dictionary representation."""
        return {
            "scene_name": self.scene_name,
            "objects": [obj.to_dict() for obj in self.objects],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> SceneInfoData:
        """Build a :class:`SceneInfoData` from a plain dictionary."""
        raw_objects = data.get("objects", [])
        objects = [ObjectInfo.from_dict(item) for item in raw_objects]
        return cls(
            scene_name=str(data.get("scene_name", data.get("name", ""))),
            objects=objects,
        )

    @property
    def object_count(self) -> int:
        """Number of objects in this snapshot."""
        return len(self.objects)


# Backward-compatible name used by early milestone code. There is exactly one
# scene model class; its actual runtime name is ``SceneInfoData``.
SceneInfo = SceneInfoData


@dataclass(frozen=True, slots=True)
class ToolResult(Generic[ResultDataT]):
    """
    Generic result envelope for tool invocations.

    Used by bridges and MCP so both sides share the same success/error
    contract. ``data`` is always a JSON-ready dict at the transport edge.
    """

    success: bool
    tool: str
    data: Optional[ResultDataT] = None
    error: Optional[str] = None
    message: str = ""

    def to_dict(self) -> JSONDict:
        """Return a JSON-serializable dictionary representation."""
        payload: JSONDict = {
            "success": self.success,
            "tool": self.tool,
            "message": self.message,
        }
        if self.data is not None:
            payload["data"] = to_json_compatible(self.data)
        if self.error is not None:
            payload["error"] = self.error
        return payload

    @classmethod
    def ok(
        cls,
        tool: str,
        data: Optional[ResultDataT] = None,
        message: str = "",
    ) -> ToolResult[ResultDataT]:
        """Factory for a successful tool result."""
        return cls(success=True, tool=tool, data=data, message=message)

    @classmethod
    def fail(cls, tool: str, error: str, message: str = "") -> ToolResult:
        """Factory for a failed tool result."""
        return cls(
            success=False,
            tool=tool,
            error=error,
            message=message or error,
        )


@dataclass(frozen=True, slots=True)
class ToolExample:
    """
    Example invocation used for docs, discovery, and LLM few-shot hints.
    """

    description: str
    arguments: JSONDict = field(default_factory=dict)
    expected_output_summary: str = ""

    def to_dict(self) -> JSONDict:
        """Serialize this example for discovery / MCP metadata."""
        return {
            "description": self.description,
            "arguments": dict(self.arguments),
            "expected_output_summary": self.expected_output_summary,
        }


@dataclass(frozen=True, slots=True)
class ToolDescriptor:
    """
    Discovery record returned by :meth:`ToolRegistry.list_tools`.

    This is the public catalog shape later exposed through MCP.
    """

    name: str
    description: str
    category: str
    version: str
    parameters: JSONDict
    output_schema: JSONDict
    examples: List[JSONDict]
    permission_level: str
    # Extended metadata (optional for consumers that only need the core set)
    human_description: str = ""
    llm_description: str = ""
    tags: List[str] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)
    estimated_execution_cost: float = 0.1
    safe_to_parallelize: bool = True
    mutates_scene: bool = False
    requires_confirmation: bool = False

    def to_dict(self) -> JSONDict:
        """Serialize the full discovery record."""
        return {
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "version": self.version,
            "parameters": self.parameters,
            "output_schema": self.output_schema,
            "examples": list(self.examples),
            "permission_level": self.permission_level,
            "human_description": self.human_description,
            "llm_description": self.llm_description,
            "tags": list(self.tags),
            "keywords": list(self.keywords),
            "estimated_execution_cost": self.estimated_execution_cost,
            "safe_to_parallelize": self.safe_to_parallelize,
            "mutates_scene": self.mutates_scene,
            "requires_confirmation": self.requires_confirmation,
        }
