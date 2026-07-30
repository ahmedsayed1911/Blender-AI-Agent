# Architecture — Blender AI Agent

## Goal

Build the best local AI assistant for Blender by letting a coding LLM
(**Qwen3-Coder-Next** via **Ollama**) control **Blender** **only** through
**MCP tools** — never by emitting raw `bpy` during normal operation.

## Target data flow

```
User
  ↓
Qwen3-Coder-Next (Ollama)
  ↓
MCP Client
  ↓
FastMCP Server          (mcp_server/)
  ↓
IBridge                 (core/bridge/)
  ↓
ToolRegistry + Tool     (core/tools/)
  ↓
Blender Add-on          (blender_addon/)  — bpy adapters
  ↓
Blender API (bpy)
```

## Architecture diagram (current + target)

```
┌─────────────────────────────────────────────────────────────────┐
│                         LLM Host                                 │
│              Qwen3-Coder-Next @ Ollama (future)                  │
└────────────────────────────┬────────────────────────────────────┘
                             │ MCP tool calls only
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  mcp_server/                                                     │
│  ┌──────────────┐    ┌─────────────────┐    ┌────────────────┐  │
│  │ FastMCP app  │───▶│ Auto-registration│───▶│ MCPToolService │  │
│  │  server.py   │    │ mcp_registration │    │  + validation  │  │
│  └──────────────┘    └────────┬────────┘    └────────┬───────┘  │
└───────────────────────────────┼───────────────────────┼─────────┘
                                │                         │
                    Tool Metadata│                         │ IBridge
                                ▼                         ▼
┌─────────────────────────────────────────────────────────────────┐
│  core/  (canonical)                                              │
│  ┌────────────┐  ┌─────────────┐  ┌──────────┐  ┌────────────┐ │
│  │ Tool (ABC) │  │ ToolRegistry│  │  Models  │  │ Serialize  │ │
│  │ + Metadata │  │ list_tools()│  │ Object/  │  │  (edge)    │ │
│  │ + Category │  │             │  │ SceneInfo│  │            │ │
│  └─────┬──────┘  └──────┬──────┘  └──────────┘  └────────────┘ │
│        │                │                                        │
│        ▼                ▼                                        │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │ IBridge: LocalBridge | SocketBridge* | MCPBridge* | …*   │   │
│  └──────────────────────────────────────────────────────────┘   │
└────────────────────────────┬────────────────────────────────────┘
                             │ LocalBridge (now) / remote (later)
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  blender_addon/                                                  │
│  panel → operators → bridge facade → scene (bpy → SceneInfoData) │
└─────────────────────────────────────────────────────────────────┘

* Stubs only — networking not implemented.
```

## Typed data path (Refactor #5)

```
bpy  →  Typed Models (SceneInfoData / ObjectInfo)
     →  Tool[SceneInfoData]
     →  LocalBridge / BridgeResult[SceneInfoData]
     →  MCP adapter serialization
     →  Tool.execute()
     →  IBridge.call_tool()
     →  JSON (serialization edge)
     →  MCP / System Console
```

Business logic never builds JSON strings. Transport does.

## Package responsibilities

| Package | Role |
|---------|------|
| `core/` | Canonical models, Tool ABC, registry, bridges, DI, MCP auto-reg |
| `core/tools/` | Tool framework + `SceneInfoTool` |
| `core/bridge/` | `IBridge` + Local / Socket / MCP / Network implementations |
| `blender_addon/` | Blender UI + `bpy` collectors; facades over `core` |
| `mcp_server/` | FastMCP host, validation, service DI |
| `tests/` | Unit tests (no Blender required for pure logic) |
| `docs/` | Architecture, install, developer & tool guides |

## Tool system

Every capability is a `Tool` subclass:

| Field | Purpose |
|-------|---------|
| `name` | Stable MCP tool id |
| `description` / LLM + human text | Host + model docs |
| `category` | Exactly one of Scene, Objects, Mesh, … |
| `version` | Tool semver |
| `permission_level` | read / write / destructive / admin |
| `input_schema` / `output_schema` | JSON Schema |
| `examples` | Docs + few-shot |
| `tags` / `keywords` | Discovery |
| `estimated_execution_cost` | Scheduling hints |
| `safe_to_parallelize` | Concurrency policy |
| `mutates_scene` | Safety policy |
| `requires_confirmation` | Human-in-the-loop |
| `execute()` | Returns **typed models** |

### Categories

Scene · Objects · Mesh · Materials · Animation · Lighting · Camera ·
Rendering · Geometry Nodes · Sculpt · Utilities

### Discovery

```python
registry.list_tools()  # → List[ToolDescriptor]
```

Later exposed verbatim through MCP.

### Automatic MCP registration

```
ToolRegistry → Tool Metadata → register_tools_with_fastmcp(app, reg, bridge)
```

No hand-written `@app.tool` per tool.

## Bridge swappability

Milestone 2 activates `SocketBridge` only as a minimal loopback JSON-lines
boundary. The add-on polls it on Blender's main thread. It supports health
checks and registry tool calls only; the generic network and MCP bridge
abstractions remain placeholders.

| Implementation | Status |
|----------------|--------|
| `LocalBridge` | **Active** — in-process |
| `SocketBridge` | **Active** — minimal loopback JSON-lines bridge |
| `MCPBridge` | Stub |
| `NetworkBridge` | Stub (`BlenderBridge` legacy alias) |

Hosts depend on `IBridge` only.

## Dependency injection

```python
from core.di import build_container, set_container

container = build_container(scene_collector=collect_scene_info)
set_container(container)  # optional process default for UI
```

Registry, bridge, and services accept constructor injection. Globals are
optional conveniences for the Blender sidebar, not required by libraries.

## Design principles

1. **Tools over code generation** — LLM calls MCP tools only.
2. **One canonical model layer** — `core.models` only.
3. **JSON at the edge** — never inside `scene` collectors.
4. **Hundreds of tools without redesign** — ABC + registry + auto MCP.
5. **Swappable transport** — `IBridge`.
6. **Backward compatible facades** — milestone-1 APIs still work.

## Scaling to hundreds of tools

1. Add `core/tools/<domain>/<name>.py` subclassing `Tool`.
2. Register in the default registry factory (or plugin entry points later).
3. MCP picks it up automatically via metadata.
4. Categories + permission metadata feed future policy / UI grouping.
5. No changes to FastMCP server wiring, operators, or bridge contracts.

## Milestone 3 design path

`Qwen -> DesignPlan JSON -> validation -> confirmation -> MCP ->
SocketBridge -> Blender main thread -> LocalBridge -> ToolRegistry -> Tool`.
Only the Blender service converts public rotation degrees to radians.
Rollback is internal identity-tracked compensation, not an LLM delete tool.

## Phase 2 rendering boundary

Styling, collection organization, fixed camera aiming, and Eevee setup remain
typed Tool calls. `render_preview` accepts a filename stem only. Blender
resolves it beneath the project-controlled preview directory, renders one
still PNG, and returns typed metadata. The external executor performs a second
PNG header, dimensions, size, camera, light, object-preservation integrity
check. This is deterministic integrity validation, not an aesthetic judgment.
# Milestone 4 design-intelligence boundary

`design_intelligence/` is a pure-Python layer outside Blender. It may depend on
canonical core models but imports neither `bpy`, FastMCP, nor Add-on modules.
It transforms schema-validated semantic intent into a prevalidated
`ComponentPlan`, then compiles only registered safe MCP Tool steps. Blender
mutation, rollback, transport serialization, camera framing, and preview
validation retain their existing boundaries.

## Milestone 9 model-delivery boundary

`JobRunner -> LocalBlenderWorker -> MCP export_glb -> Blender selection-isolated
export -> GLB validation -> revision artifact store -> ID-based API -> Three.js`.
The Blender Tool returns typed export metadata. JSON conversion occurs at the
MCP/artifact boundary. The browser can derive only same-origin API URLs from a
validated artifact ID and cannot submit filesystem paths or exporter options.

## Milestone 10 browser boundary

`React Studio -> /api/v1 -> JobRunner -> MCP -> Blender`. Project, job,
revision, artifact, health, confirmation, and cancellation operations remain
API-only. TanStack Query owns server state; EventSource provides progress with
polling fallback. The shared viewer accepts an opaque artifact ID only.
# Milestone 11 geometry boundary

Semantic generator plugins now emit a pure-Python `GeometrySpecification`.
The deterministic geometry compiler validates its skeleton, profiles,
attachments, and complexity before producing a `GeometryPlan`. Only three
allowlisted owned-mesh Tools cross MCP into Blender. Typed topology results are
serialized at the existing MCP/artifact boundary. See
[Controlled Geometry Engine](geometry_engine.md).

Animation is a separate fixed-preset compiler after geometry generation. It
emits owned, confirmed MCP operations and controlled video artifacts without
exposing arbitrary keyframes. See [Controlled Animation Engine](animation_engine.md).

General objects are composed rather than hardcoded per noun: a prompt selects
an object family, a bounded grammar of reusable structural patterns produces
semantic components, and the result compiles into the same controlled geometry
pipeline. The planner proposes structure only, under a strict schema, and
deterministic policy validates and clamps everything it returns. See
[General 3D Engine](general_3d_engine.md). Creature anatomy uses the same
principle for archetype-driven topology — see [Anatomy Engine](anatomy_engine.md).

Renders are scoped to one revision so a long-running Blender session can serve
repeated generations without earlier subjects leaking into a PNG, MP4, GLB, or
vision critique. See [Scene Isolation](scene_isolation.md).
