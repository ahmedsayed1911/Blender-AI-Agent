"""
SceneInfoTool — read-only snapshot of the active Blender scene.
"""

from __future__ import annotations

from typing import Any, Callable, Optional, Protocol

from core.categories import ToolCategory
from core.constants import TOOL_SCENE_INFO
from core.models import SceneInfoData, ToolExample
from core.tools.base import PermissionLevel, Tool, ToolMetadata


class SceneCollector(Protocol):
    """Callable that returns a typed :class:`~core.models.SceneInfoData`."""

    def __call__(self, scene: Any = None) -> SceneInfoData: ...


# JSON Schemas for discovery / future MCP validation.
_INPUT_SCHEMA = {
    "type": "object",
    "properties": {},
    "additionalProperties": False,
    "description": "No parameters. Uses the active Blender scene.",
}

_OUTPUT_SCHEMA = {
    "type": "object",
    "required": ["scene_name", "objects"],
    "properties": {
        "scene_name": {
            "type": "string",
            "description": "Name of the active Blender scene.",
        },
        "objects": {
            "type": "array",
            "description": "Objects linked to the scene.",
            "items": {
                "type": "object",
                "required": [
                    "name",
                    "type",
                    "location",
                    "rotation",
                    "scale",
                    "selected",
                    "collection",
                    "visibility",
                ],
                "properties": {
                    "name": {"type": "string"},
                    "type": {"type": "string"},
                    "location": {
                        "type": "array",
                        "items": {"type": "number"},
                        "minItems": 3,
                        "maxItems": 3,
                    },
                    "rotation": {
                        "type": "array",
                        "items": {"type": "number"},
                        "minItems": 3,
                        "maxItems": 3,
                    },
                    "scale": {
                        "type": "array",
                        "items": {"type": "number"},
                        "minItems": 3,
                        "maxItems": 3,
                    },
                    "selected": {"type": "boolean"},
                    "collection": {"type": "string"},
                    "visibility": {"type": "boolean"},
                },
            },
        },
    },
    "additionalProperties": False,
}


class SceneInfoTool(Tool[SceneInfoData]):
    """
    Collect a typed :class:`~core.models.SceneInfoData` from Blender.

    Execution returns a dataclass — never a JSON string. Serialization
    is the bridge / MCP transport layer's responsibility.

    The scene collector is injected so ``core`` never imports ``bpy`` or
    the Blender add-on package directly.
    """

    def __init__(
        self,
        scene_collector: Optional[Callable[..., SceneInfoData]] = None,
    ) -> None:
        """
        Args:
            scene_collector: Callable ``(scene=None) -> SceneInfoData``.
                Required at execute-time; may be bound later via
                :meth:`bind_collector` for deferred wiring.
        """
        self._scene_collector = scene_collector
        self._meta = ToolMetadata(
            name=TOOL_SCENE_INFO,
            human_description=(
                "Get structured information about the active Blender scene "
                "and its objects."
            ),
            llm_description=(
                "Return a structured snapshot of the active Blender scene. "
                "Includes scene_name and a list of objects with name, type, "
                "location, rotation, scale, selected, collection, and "
                "visibility. Prefer this tool over generating raw bpy code."
            ),
            category=ToolCategory.SCENE,
            version="1.0.0",
            permission_level=PermissionLevel.READ,
            input_schema=dict(_INPUT_SCHEMA),
            output_schema=dict(_OUTPUT_SCHEMA),
            examples=(
                ToolExample(
                    description="Inspect the current scene",
                    arguments={},
                    expected_output_summary=(
                        "SceneInfoData with scene_name and objects[]"
                    ),
                ),
            ),
            tags=("scene", "inspect", "read-only"),
            keywords=("scene", "objects", "hierarchy", "snapshot", "info"),
            estimated_execution_cost=0.15,
            safe_to_parallelize=True,
            mutates_scene=False,
            requires_confirmation=False,
        )

    @property
    def metadata(self) -> ToolMetadata:
        return self._meta

    def bind_collector(
        self,
        scene_collector: Callable[..., SceneInfoData],
    ) -> SceneInfoTool:
        """Bind or replace the scene collector (fluent)."""
        self._scene_collector = scene_collector
        return self

    def execute(self, **kwargs: Any) -> SceneInfoData:
        """
        Run scene inspection.

        Returns:
            :class:`~core.models.SceneInfoData` (typed model, not JSON).
        """
        if self._scene_collector is None:
            raise RuntimeError(
                "SceneInfoTool has no scene_collector. "
                "Bind one via SceneInfoTool(scene_collector=...) or "
                "bind_collector() before execute()."
            )
        scene = kwargs.get("scene", None)
        if scene is not None:
            result = self._scene_collector(scene=scene)
        else:
            result = self._scene_collector()

        if isinstance(result, SceneInfoData):
            return result
        if isinstance(result, dict):
            return SceneInfoData.from_dict(result)
        raise TypeError(
            f"Scene collector returned {type(result)!r}, expected SceneInfoData"
        )


def build_scene_info_tool(
    scene_collector: Optional[Callable[..., SceneInfoData]] = None,
) -> SceneInfoTool:
    """Factory for :class:`SceneInfoTool` (DI-friendly)."""
    return SceneInfoTool(scene_collector=scene_collector)
