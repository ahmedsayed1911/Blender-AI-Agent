"""
Backward-compatible adapters for the pre-refactor ToolDefinition API.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional

from core.categories import ToolCategory
from core.models import ToolExample
from core.tools.base import PermissionLevel, Tool, ToolMetadata
from core.types import JSONDict

ToolHandler = Callable[..., Any]


@dataclass
class ToolDefinition:
    """
    Legacy metadata + handler pair.

    Still supported by :class:`~core.tools.registry.ToolRegistry` for
    backward compatibility. Prefer subclassing :class:`Tool` for new work.
    """

    name: str
    description: str
    handler: ToolHandler
    category: ToolCategory = ToolCategory.UTILITIES
    version: str = "0.1.0"
    permission_level: PermissionLevel = PermissionLevel.READ
    input_schema: Optional[JSONDict] = None
    output_schema: Optional[JSONDict] = None

    def invoke(self, **kwargs: Any) -> Any:
        """Execute the legacy handler."""
        return self.handler(**kwargs)

    def to_tool(self) -> Tool:
        """Wrap this definition as a :class:`CallableTool`."""
        return CallableTool.from_definition(self)


class CallableTool(Tool):
    """
    Adapter that turns a plain callable into a first-class :class:`Tool`.
    """

    def __init__(
        self,
        *,
        name: str,
        description: str,
        handler: ToolHandler,
        category: ToolCategory = ToolCategory.UTILITIES,
        version: str = "0.1.0",
        permission_level: PermissionLevel = PermissionLevel.READ,
        input_schema: Optional[JSONDict] = None,
        output_schema: Optional[JSONDict] = None,
        mutates_scene: bool = False,
    ) -> None:
        self._handler = handler
        self._meta = ToolMetadata(
            name=name,
            human_description=description,
            llm_description=description,
            category=category,
            version=version,
            permission_level=permission_level,
            input_schema=input_schema
            or {
                "type": "object",
                "properties": {},
                "additionalProperties": True,
            },
            output_schema=output_schema
            or {
                "type": "object",
                "additionalProperties": True,
            },
            examples=(),
            tags=("legacy", "callable"),
            keywords=(),
            estimated_execution_cost=0.1,
            safe_to_parallelize=not mutates_scene,
            mutates_scene=mutates_scene,
            requires_confirmation=mutates_scene,
        )

    @classmethod
    def from_definition(cls, definition: ToolDefinition) -> CallableTool:
        """Build a :class:`CallableTool` from a legacy definition."""
        return cls(
            name=definition.name,
            description=definition.description,
            handler=definition.handler,
            category=definition.category,
            version=definition.version,
            permission_level=definition.permission_level,
            input_schema=definition.input_schema,
            output_schema=definition.output_schema,
        )

    @property
    def metadata(self) -> ToolMetadata:
        return self._meta

    @property
    def handler(self) -> ToolHandler:
        """Expose the underlying callable (tests / legacy introspection)."""
        return self._handler

    def execute(self, **kwargs: Any) -> Any:
        return self._handler(**kwargs)
