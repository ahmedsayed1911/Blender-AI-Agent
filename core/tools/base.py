"""
Abstract Tool base class and metadata for Blender AI Agent.

Every Blender-facing capability that the LLM may invoke must be a
:class:`Tool` subclass. The LLM never generates raw ``bpy``; it only
calls tools discovered from the registry / MCP surface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Generic, List, Sequence, TypeVar

from core.categories import ToolCategory
from core.models import ToolDescriptor, ToolExample
from core.types import JSONDict

ToolOutputT = TypeVar("ToolOutputT")


class PermissionLevel(str, Enum):
    """
    Coarse permission tier for a tool.

    Future policy engines can gate WRITE / DESTRUCTIVE tools behind
    confirmation or allow-lists.
    """

    READ = "read"
    WRITE = "write"
    DESTRUCTIVE = "destructive"
    ADMIN = "admin"


@dataclass(frozen=True, slots=True)
class ToolMetadata:
    """
    Full metadata required for discovery, MCP registration, and policy.

    Attributes:
        name: Stable tool id (MCP tool name).
        human_description: Short description for UI / docs.
        llm_description: Richer description optimized for the model.
        category: Exactly one :class:`ToolCategory`.
        version: Semver-ish tool version string.
        permission_level: Safety tier.
        input_schema: JSON Schema for arguments.
        output_schema: JSON Schema for the success payload.
        examples: Few-shot / documentation examples.
        tags: Free-form tags for filtering.
        keywords: Extra search terms for discovery.
        estimated_execution_cost: Relative cost hint in ``[0.0, 1.0]``.
        safe_to_parallelize: Whether concurrent calls are safe.
        mutates_scene: Whether the tool changes Blender state.
        requires_confirmation: Whether a human confirm step is advised.
    """

    name: str
    human_description: str
    llm_description: str
    category: ToolCategory
    version: str
    permission_level: PermissionLevel
    input_schema: JSONDict
    output_schema: JSONDict
    examples: tuple[ToolExample, ...] = field(default_factory=tuple)
    tags: tuple[str, ...] = field(default_factory=tuple)
    keywords: tuple[str, ...] = field(default_factory=tuple)
    estimated_execution_cost: float = 0.1
    safe_to_parallelize: bool = True
    mutates_scene: bool = False
    requires_confirmation: bool = False

    def to_descriptor(self) -> ToolDescriptor:
        """Convert metadata into a discovery :class:`ToolDescriptor`."""
        # ``description`` prefers the LLM-oriented text for MCP hosts.
        description = self.llm_description or self.human_description
        return ToolDescriptor(
            name=self.name,
            description=description,
            category=self.category.value,
            version=self.version,
            parameters=dict(self.input_schema),
            output_schema=dict(self.output_schema),
            examples=[ex.to_dict() for ex in self.examples],
            permission_level=self.permission_level.value,
            human_description=self.human_description,
            llm_description=self.llm_description,
            tags=list(self.tags),
            keywords=list(self.keywords),
            estimated_execution_cost=self.estimated_execution_cost,
            safe_to_parallelize=self.safe_to_parallelize,
            mutates_scene=self.mutates_scene,
            requires_confirmation=self.requires_confirmation,
        )


class Tool(ABC, Generic[ToolOutputT]):
    """
    Abstract base class for every agent tool.

    Subclasses must provide :attr:`metadata` and implement :meth:`execute`.
    ``execute`` should return **typed models** (or other non-JSON domain
    objects). Transport layers serialize results at the edge.
    """

    @property
    @abstractmethod
    def metadata(self) -> ToolMetadata:
        """Return static metadata for this tool instance."""

    # ------------------------------------------------------------------
    # Convenience accessors required by the architecture contract
    # ------------------------------------------------------------------

    @property
    def name(self) -> str:
        """Stable tool identifier."""
        return self.metadata.name

    @property
    def description(self) -> str:
        """Primary description (LLM-oriented when available)."""
        return self.metadata.llm_description or self.metadata.human_description

    @property
    def category(self) -> ToolCategory:
        """Tool category (exactly one)."""
        return self.metadata.category

    @property
    def version(self) -> str:
        """Tool version string."""
        return self.metadata.version

    @property
    def permission_level(self) -> PermissionLevel:
        """Permission tier."""
        return self.metadata.permission_level

    @property
    def input_schema(self) -> JSONDict:
        """JSON Schema for tool arguments."""
        return self.metadata.input_schema

    @property
    def output_schema(self) -> JSONDict:
        """JSON Schema for the success payload."""
        return self.metadata.output_schema

    @property
    def examples(self) -> Sequence[ToolExample]:
        """Documentation / few-shot examples."""
        return self.metadata.examples

    @abstractmethod
    def execute(self, **kwargs: Any) -> ToolOutputT:
        """
        Run the tool.

        Returns:
            A typed domain object (preferred) or a plain value. Do not
            build JSON strings here; explicit transport adapters serialize.
        """

    def to_descriptor(self) -> ToolDescriptor:
        """Return the discovery descriptor for this tool."""
        return self.metadata.to_descriptor()

    def invoke(self, **kwargs: Any) -> ToolOutputT:
        """
        Alias for :meth:`execute` (backward-compatible with ToolDefinition).
        """
        return self.execute(**kwargs)
