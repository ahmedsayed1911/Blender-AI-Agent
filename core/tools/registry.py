"""
Tool registry with discovery support for Blender AI Agent.

Registers :class:`~core.tools.base.Tool` instances (and legacy
:class:`~core.tools.compatibility.ToolDefinition` adapters).
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence, Union

from core.models import ToolDescriptor
from core.tools.base import Tool
from core.tools.compatibility import ToolDefinition

Registrable = Union[Tool[Any], ToolDefinition]


def _as_tool(item: Registrable) -> Tool[Any]:
    """Normalize a registrable object to a :class:`Tool`."""
    if isinstance(item, ToolDefinition):
        return item.to_tool()
    if isinstance(item, Tool):
        return item
    raise TypeError(f"Cannot register type {type(item)!r} as a tool")


class ToolRegistry:
    """
    In-process registry of named tools.

    Supports:
    - primary name registration
    - aliases (e.g. ``get_scene_info`` → ``scene_info``)
    - discovery via :meth:`list_tools`
    - dependency injection (construct and pass; globals optional)
    """

    def __init__(
        self,
        tools: Optional[Mapping[str, Registrable]] = None,
        *,
        default_tools: Optional[Sequence[Tool[Any]]] = None,
        aliases: Optional[Mapping[str, str]] = None,
    ) -> None:
        """
        Args:
            tools: Optional mapping of name → Tool/ToolDefinition.
                When the same object is referenced under multiple keys,
                extra keys become aliases of the first canonical entry.
            default_tools: Optional sequence of Tool instances registered
                by each tool's canonical ``name``.
            aliases: Optional mapping alias → canonical name.
        """
        self._tools: Dict[str, Tool[Any]] = {}
        self._aliases: Dict[str, str] = dict(aliases or {})

        if tools is not None:
            self._load_mapping(tools)
        elif default_tools is not None:
            for tool in default_tools:
                self.register(tool)

    def _load_mapping(self, tools: Mapping[str, Registrable]) -> None:
        """Load a name→tool mapping, preserving multi-key aliases."""
        # Map id(raw_definition_or_tool) → first key used (canonical).
        identity_canonical: Dict[int, str] = {}

        for key, raw in tools.items():
            raw_id = id(raw)
            tool = _as_tool(raw)

            if raw_id in identity_canonical:
                canonical = identity_canonical[raw_id]
                if key != canonical:
                    self._aliases[key] = canonical
                continue

            # First sighting of this object: register under key.
            # If metadata name differs and is free, also index it.
            self._tools[key] = tool
            identity_canonical[raw_id] = key
            if tool.name != key and tool.name not in self._tools:
                self._aliases[tool.name] = key

    def register(
        self,
        tool: Registrable,
        *,
        aliases: Sequence[str] = (),
    ) -> None:
        """Register or replace a tool by its canonical name."""
        resolved = _as_tool(tool)
        self._tools[resolved.name] = resolved
        for alias in aliases:
            if alias != resolved.name:
                self._aliases[alias] = resolved.name

    def register_definition(self, definition: ToolDefinition) -> None:
        """Register a legacy :class:`ToolDefinition`."""
        self.register(definition)

    def resolve_name(self, name: str) -> str:
        """Resolve aliases to the canonical registry key."""
        if name in self._tools:
            return name
        if name in self._aliases:
            return self._aliases[name]
        return name

    def get(self, name: str) -> Optional[Tool[Any]]:
        """Return a tool by name or alias, or ``None``."""
        canonical = self.resolve_name(name)
        return self._tools.get(canonical)

    def require(self, name: str) -> Tool[Any]:
        """Return a tool or raise :class:`KeyError`."""
        tool = self.get(name)
        if tool is None:
            known = ", ".join(self.names()) or "(none)"
            raise KeyError(f"Unknown tool '{name}'. Known tools: {known}")
        return tool

    def call(self, tool_name: str, **kwargs: Any) -> Any:
        """Look up *tool_name* and invoke :meth:`Tool.execute`."""
        return self.require(tool_name).execute(**kwargs)

    def list_tools(self) -> List[ToolDescriptor]:
        """
        Discover registered tools (unique by instance identity).

        Each descriptor includes name, description, category, version,
        parameters, output schema, examples, and permission level.
        """
        return [tool.to_descriptor() for tool in self.iter_unique_tools()]

    def iter_unique_tools(self) -> List[Tool[Any]]:
        """Return unique tool instances (aliases collapsed)."""
        seen: Dict[int, Tool[Any]] = {}
        for tool in self._tools.values():
            seen[id(tool)] = tool
        return list(seen.values())

    def names(self) -> List[str]:
        """Return sorted registered names including aliases."""
        all_names = set(self._tools.keys()) | set(self._aliases.keys())
        return sorted(all_names)

    def canonical_names(self) -> List[str]:
        """Return sorted canonical tool names only."""
        return sorted(self._tools.keys())


def list_tools(registry: ToolRegistry) -> List[ToolDescriptor]:
    """
    Module-level discovery helper.

    Equivalent to ``registry.list_tools()``; stable name for MCP / docs.
    """
    return registry.list_tools()
