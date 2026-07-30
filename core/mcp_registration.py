"""
Automatic FastMCP registration from a ToolRegistry.

Flow::

    ToolRegistry → Tool Metadata → Automatic MCP Registration

No per-tool manual ``@app.tool`` declarations are required once tools
are registered in the registry.
"""

from __future__ import annotations

import inspect
from typing import Any, Callable, List, Optional, Sequence

from core.bridge.base import IBridge
from core.models import ToolDescriptor
from core.tools.base import Tool
from core.tools.registry import ToolRegistry, list_tools
from core.serialization import to_json_dict


def descriptors_from_registry(registry: ToolRegistry) -> List[ToolDescriptor]:
    """Return discovery descriptors for every unique registered tool."""
    return list_tools(registry)


def make_bridge_handler(
    bridge: IBridge,
    tool_name: str,
    input_schema: Optional[dict] = None,
) -> Callable[..., Any]:
    """
    Build a FastMCP-compatible callable that routes through *bridge*.
    """

    def execute(arguments: dict[str, Any]) -> Any:
        result = bridge.call_tool(tool_name, **arguments)
        if not result.success:
            raise RuntimeError(result.error or f"Tool '{tool_name}' failed")
        return to_json_dict(result.data)

    if not (input_schema or {}).get("properties"):
        def _handler() -> Any:
            return execute({})
    else:
        properties = (input_schema or {}).get("properties", {})
        required = set((input_schema or {}).get("required", ()))

        def _handler(**kwargs: Any) -> Any:
            return execute({
                key: value for key, value in kwargs.items()
                if value is not None or key in required
            })
        annotations = {
            "string": str,
            "number": float,
            "integer": int,
            "boolean": bool,
            "array": list,
            "object": dict,
        }
        _handler.__signature__ = inspect.Signature(  # type: ignore[attr-defined]
            parameters=[
                inspect.Parameter(
                    name,
                    inspect.Parameter.KEYWORD_ONLY,
                    default=(
                        inspect.Parameter.empty if name in required else None
                    ),
                    annotation=annotations.get(spec.get("type"), Any),
                )
                for name, spec in properties.items()
            ]
        )

    _handler.__name__ = tool_name.replace(".", "_")
    _handler.__doc__ = f"Auto-registered MCP handler for tool '{tool_name}'."
    return _handler


def register_tools_with_fastmcp(
    app: Any,
    registry: ToolRegistry,
    bridge: IBridge,
    *,
    include: Optional[Sequence[str]] = None,
) -> List[str]:
    """
    Register every tool in *registry* onto a FastMCP *app*.

    Args:
        app: FastMCP application instance (duck-typed: needs ``.tool``).
        registry: Source of tools and metadata.
        bridge: Execution bridge (usually remote to Blender later).
        include: Optional allow-list of tool names; default = all.

    Returns:
        List of registered tool names.

    Notes:
        Does not start networking. Safe to call when FastMCP is installed.
    """
    allowed = set(include) if include is not None else None
    registered: List[str] = []

    for tool in registry.iter_unique_tools():
        meta = tool.metadata
        if allowed is not None and meta.name not in allowed:
            continue
        handler = make_bridge_handler(bridge, meta.name, meta.input_schema)
        # FastMCP: app.tool(name=..., description=...)(handler)
        decorator = app.tool(
            name=meta.name,
            description=meta.llm_description or meta.human_description,
            meta={
                "category": meta.category.value,
                "version": meta.version,
                "permission_level": meta.permission_level.value,
                "input_schema": meta.input_schema,
                "output_schema": meta.output_schema,
                "human_description": meta.human_description,
                "llm_description": meta.llm_description,
                "examples": [example.to_dict() for example in meta.examples],
                "keywords": list(meta.keywords),
                "tags": list(meta.tags),
                "estimated_cost": meta.estimated_execution_cost,
                "mutates_scene": meta.mutates_scene,
                "safe_to_parallelize": meta.safe_to_parallelize,
                "requires_confirmation": meta.requires_confirmation,
            },
        )
        decorator(handler)
        registered.append(meta.name)

    return registered


def build_mcp_tool_table(registry: ToolRegistry) -> List[dict]:
    """
    Build a plain list of tool metadata dicts for hosts that are not
    FastMCP (e.g. status CLI, docs generators).
    """
    return [d.to_dict() for d in descriptors_from_registry(registry)]
