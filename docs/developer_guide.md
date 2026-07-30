# Developer Guide

## Repository map

```
Blender-AI-Agent/
├── core/                     # Canonical architecture
│   ├── models.py             # ObjectInfo, SceneInfoData, ToolDescriptor, …
│   ├── categories.py         # ToolCategory enum
│   ├── serialization.py      # JSON only here (and bridge edge)
│   ├── di.py                 # ServiceContainer, factories
│   ├── mcp_registration.py   # Auto FastMCP registration
│   ├── tools/
│   │   ├── base.py           # Tool ABC + ToolMetadata
│   │   ├── registry.py       # ToolRegistry + list_tools()
│   │   ├── compatibility.py  # Legacy ToolDefinition adapter
│   │   └── scene_info.py     # SceneInfoTool
│   └── bridge/
│       ├── base.py           # IBridge, BridgeResult
│       ├── local.py          # LocalBridge (active)
│       ├── socket_bridge.py  # Stub
│       ├── mcp_bridge.py     # Stub
│       └── network.py        # Stub
├── blender_addon/            # bpy UI + collectors
├── mcp_server/               # FastMCP host
├── tests/
└── docs/
```

## Principles

1. **Never teach the LLM to emit `bpy`.** Add a `Tool` instead.
2. **One model source:** `core.models`.
3. **Return typed objects from `execute()`.** `LocalBridge` preserves them;
   serialize only in presentation or MCP transport adapters.
4. **Inject dependencies** in tests (`build_container`, custom registries).
5. **Keep facades working** (`blender_addon.tools.ToolRegistry`, etc.).

## Running tests

```powershell
python -m pytest -q
```

The normal suite must not import `bpy` or require Blender/network. Test
responsibilities are separated as follows:

- `tests/unit/`: isolated normal-Python tests;
- `tests/integration/`: normal-Python cross-layer tests with injected fakes;
- `tests/blender/`: background-mode checks using Blender's bundled Python.

Run the Blender checks separately:

```powershell
& "<BLENDER_EXECUTABLE>" --background --factory-startup --python "tests/blender/validate_read_only.py"
```

Do not install FastMCP into Blender for these checks. The add-on and core
read-only path use only Blender's bundled modules and the Python standard
library; FastMCP remains in the external MCP host.

## Dependency injection

```python
from core.di import build_container, reset_container
from core.models import SceneInfoData

container = build_container(
    scene_collector=lambda scene=None: SceneInfoData("Test", []),
)
result = container.bridge.call_tool("scene_info")
assert result.success
reset_container()
```

## Adding a bridge implementation

1. Subclass `IBridge` in `core/bridge/`.
2. Implement `call_tool` (and `connect` / `disconnect` if remote).
3. Inject it: `build_container(bridge=MyBridge(...))`.
4. No changes to operators or tool classes.

## MCP auto-registration

```python
from core.mcp_registration import register_tools_with_fastmcp

register_tools_with_fastmcp(app, registry, bridge)
```

Every tool’s `metadata.llm_description` becomes the MCP description.

## Milestone 2 runtime checks

```powershell
python -m pytest -q
python -m unittest discover -s tests -v
python -m mcp_client.smoke --tool scene_info
python run_demo.py "What objects are in the current Blender scene?"
```

The Blender boundary is deliberately limited to loopback `ping` and
`call_tool` messages. Tool execution stays on Blender's main thread.

## Versioning

- Project version: `core.constants.PROJECT_VERSION`
- Per-tool version: `ToolMetadata.version` (independent evolution)

## Backward compatibility

| Legacy API | Status |
|------------|--------|
| `ToolDefinition` | Supported via `CallableTool` adapter |
| `scene_info()` | Returns canonical `SceneInfoData`; use `scene_info_dict()` for legacy JSON |
| `SceneInfo` | Compatibility alias of `SceneInfoData` |
| `blender_addon.scene.ObjectInfo` | Re-export of `core.models.ObjectInfo` |
| `LocalBridge` / `BridgeResult` | Still importable from add-on facades |
| `BlenderBridge` | Legacy name over `NetworkBridge` stub |

## Phase 1 validation

```powershell
python -m pytest -q
python -m unittest discover -s tests -v
python -m compileall -q core blender_addon mcp_server mcp_client ollama_adapter design_runtime tests
```

Run `tests/blender/validate_mutation_tools.py` with Blender
`--background --factory-startup`. Orchestration calls mutations only via MCP.

Phase 2 additionally uses `tests/blender/validate_visual_phase2.py`. It renders
a temporary 512×512 Eevee PNG, validates it, and removes the file. Normal tests
must use fake adapters and never start Blender, Ollama, FastMCP, or rendering.
# Design-intelligence development

Keep `design_intelligence/` dependency-free from `bpy`, FastMCP, and Add-on
modules. Add semantic definitions to the local component catalog, deterministic
placement to the appropriate room strategy, pre-execution footprint tests, and
compile only to existing safe MCP Tools.
