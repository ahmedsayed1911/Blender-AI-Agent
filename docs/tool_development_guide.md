# Tool Development Guide

This guide explains how to add a new Blender capability as an MCP-ready
**Tool** without teaching the LLM to write `bpy`.

## Checklist

1. Pick **exactly one** `ToolCategory`.
2. Subclass `core.tools.base.Tool`.
3. Define full `ToolMetadata` (schemas, examples, safety flags).
4. Implement `execute(**kwargs)` → **typed models** (not JSON strings).
5. Put `bpy` access in a small collector module (add-on layer).
6. Register the tool on the default registry (with aliases if needed).
7. Add unit tests with an injected collector / fake bridge.
8. Done — MCP auto-registration picks up metadata.

**Do not** (this milestone): implement mutations, networking, or raw
`bpy` codegen paths.

## Minimal example (read-only pattern)

```python
# core/tools/scene/my_tool.py  (illustrative)

from core.categories import ToolCategory
from core.models import ToolExample
from core.tools.base import PermissionLevel, Tool, ToolMetadata

class MyReadTool(Tool):
    def __init__(self, collector):
        self._collector = collector
        self._meta = ToolMetadata(
            name="my_read_tool",
            human_description="Short UI blurb.",
            llm_description=(
                "Detailed instructions for the model. "
                "Prefer this tool over writing bpy."
            ),
            category=ToolCategory.SCENE,
            version="1.0.0",
            permission_level=PermissionLevel.READ,
            input_schema={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
            output_schema={
                "type": "object",
                "additionalProperties": True,
            },
            examples=(
                ToolExample(
                    description="Basic call",
                    arguments={},
                    expected_output_summary="…",
                ),
            ),
            tags=("scene", "read-only"),
            keywords=("example",),
            estimated_execution_cost=0.1,
            safe_to_parallelize=True,
            mutates_scene=False,
            requires_confirmation=False,
        )

    @property
    def metadata(self) -> ToolMetadata:
        return self._meta

    def execute(self, **kwargs):
        return self._collector()  # return a dataclass / typed result
```

Register:

```python
registry.register(MyReadTool(collector), aliases=("my_read",))
```

## Metadata field reference

| Field | Used by |
|-------|---------|
| `human_description` | UI, docs |
| `llm_description` | MCP tool description for Qwen |
| `input_schema` | MCP args / validation |
| `output_schema` | Docs + future validation |
| `examples` | Docs + few-shot |
| `tags` / `keywords` | Discovery search |
| `estimated_execution_cost` | Future schedulers |
| `safe_to_parallelize` | Future parallel fan-out |
| `mutates_scene` | Safety policy |
| `requires_confirmation` | Human confirm gates |
| `permission_level` | Allow-lists |

## Categories

Use the enum in `core.categories.ToolCategory`:

- `SCENE`, `OBJECTS`, `MESH`, `MATERIALS`, `ANIMATION`
- `LIGHTING`, `CAMERA`, `RENDERING`, `GEOMETRY_NODES`
- `SCULPT`, `UTILITIES`

## Safety defaults

| Kind | `permission_level` | `mutates_scene` | `requires_confirmation` |
|------|--------------------|-----------------|-------------------------|
| Inspect | `READ` | `False` | `False` |
| Create/edit | `WRITE` | `True` | maybe |
| Delete | `DESTRUCTIVE` | `True` | `True` |

## Discovery shape

`registry.list_tools()` returns `ToolDescriptor` objects with:

- name, description, category, version  
- parameters (= input schema), output_schema, examples  
- permission_level  
- plus extended metadata fields  

## What not to do

- Do not call `json.dumps` inside `execute()`.
- Mutation tools require strict schemas, typed outputs, finite numeric
  validation, positive scales, degree rotations, and full safety metadata.
- Never accept source, expressions, generic deletion, or arbitrary `bpy`.

File-output tools must accept logical names rather than paths, resolve output
under a controlled root, reject traversal and absolute paths, remove partial
files on failure, and return canonical typed output metadata.
- Do not duplicate `ObjectInfo` / `SceneInfoData`.
- Do not register tools only inside `server.py` by hand.
- Do not import `bpy` from `core/` — inject collectors from the add-on.
# Semantic components are not Tools

Do not add an “execute component” or arbitrary component-code Tool. A semantic
component is local declarative data compiled into existing schema-validated
Tools. New Blender capabilities still require an explicit typed Tool with rich
safety metadata and confirmation policy.
# Geometry Tool constraints

Geometry Tools must include plan, job, revision, component, and semantic-role
ownership in their strict input schema and apply it to every created Blender
object and datablock. New join, boolean, merge, modifier-application, BMesh, or
operator Tools require a separate milestone and must never be generalized from
model-provided settings. See [Controlled Geometry Engine](geometry_engine.md).
