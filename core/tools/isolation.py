"""Revision-scoped render isolation.

Renders must show exactly one revision's subject even when a long-running
Blender session still holds earlier revisions. This never deletes anything:
it only toggles ``hide_render``, which the design transaction snapshots and
restores on rollback.
"""

from __future__ import annotations

from typing import Any, Protocol

from core.categories import ToolCategory
from core.design_models import object_name
from core.models import ToolExample
from core.tools.base import PermissionLevel, Tool, ToolMetadata

NAME = {"type": "string", "minLength": 1, "maxLength": 63,
        "pattern": r"^[A-Za-z][A-Za-z0-9_ -]{0,62}$"}
MAX_ALWAYS_VISIBLE = 32

ISOLATION_SCHEMA = {
    "type": "object",
    "properties": {
        "plan_id": NAME,
        "job_id": NAME,
        "revision_id": NAME,
        "always_visible_object_names": {
            "type": "array", "items": NAME,
            "minItems": 0, "maxItems": MAX_ALWAYS_VISIBLE,
            "uniqueItems": True,
        },
        "hide_unowned_objects": {"type": "boolean"},
    },
    "required": [
        "plan_id", "job_id", "revision_id", "always_visible_object_names",
        "hide_unowned_objects",
    ],
    "additionalProperties": False,
}


class IsolationAdapter(Protocol):
    def isolate_revision_render(self, **arguments) -> Any: ...


def validate_isolation_arguments(arguments: dict[str, Any]) -> None:
    missing = set(ISOLATION_SCHEMA["required"]) - set(arguments)
    unknown = set(arguments) - set(ISOLATION_SCHEMA["properties"])
    if missing:
        raise ValueError(f"Missing required arguments: {sorted(missing)}")
    if unknown:
        raise ValueError(f"Unknown arguments: {sorted(unknown)}")
    for field in ("plan_id", "job_id", "revision_id"):
        object_name(arguments[field], field)
    names = arguments["always_visible_object_names"]
    if not isinstance(names, list) or len(names) > MAX_ALWAYS_VISIBLE:
        raise ValueError(
            f"always_visible_object_names allows at most {MAX_ALWAYS_VISIBLE} entries"
        )
    if len(names) != len(set(names)):
        raise ValueError("always_visible_object_names must be unique")
    for value in names:
        object_name(value, "always_visible_object_names")
    if not isinstance(arguments["hide_unowned_objects"], bool):
        raise ValueError("hide_unowned_objects must be a boolean")


class IsolateRevisionRenderTool(Tool[Any]):
    tool_name = "isolate_revision_render"

    def __init__(self, adapter: IsolationAdapter | None = None) -> None:
        self.adapter = adapter
        self._metadata = ToolMetadata(
            name=self.tool_name,
            human_description="Isolate Revision Render",
            llm_description=(
                "Restrict rendering to one owned revision by toggling render "
                "visibility. Never deletes objects and accepts no code, "
                "operators, or filesystem paths."
            ),
            category=ToolCategory.RENDERING, version="1.0.0",
            permission_level=PermissionLevel.WRITE,
            input_schema=ISOLATION_SCHEMA,
            output_schema={"type": "object"},
            examples=(ToolExample(
                "Isolate one revision", {}, "Typed isolation result"
            ),),
            tags=("rendering", "owned", "validated", "milestone14"),
            keywords=("isolate", "revision", "render", "visibility"),
            estimated_execution_cost=.05, safe_to_parallelize=False,
            mutates_scene=True, requires_confirmation=True,
        )

    @property
    def metadata(self) -> ToolMetadata:
        return self._metadata

    def execute(self, **kwargs: Any) -> Any:
        validate_isolation_arguments(kwargs)
        if self.adapter is None:
            raise RuntimeError(f"{self.tool_name} has no Blender adapter")
        return self.adapter.isolate_revision_render(**kwargs)


def build_isolation_tools(adapter: IsolationAdapter | None = None):
    return [IsolateRevisionRenderTool(adapter)]
