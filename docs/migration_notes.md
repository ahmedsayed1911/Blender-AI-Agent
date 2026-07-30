# Migration Notes (Architecture Refactor)

This document describes how existing code maps to the refactored
architecture. **No intentional breaking changes** were introduced for
milestone-1 public APIs.

## Import map

| Before | After (preferred) | Still works |
|--------|-------------------|-------------|
| `blender_addon.scene.ObjectInfo` | `core.models.ObjectInfo` | re-export |
| `blender_addon.scene.SceneInfoData` | `core.models.SceneInfoData` | canonical |
| `ToolDefinition` + handler | `Tool` subclass | `ToolDefinition` adapter |
| `LocalBridge` in add-on only | `core.bridge.LocalBridge` | add-on re-export |
| Manual MCP `@app.tool` | `register_tools_with_fastmcp` | status CLI still lists tools |
| `scene_info()` → dict | `scene_info()` / `collect_scene_info()` → `SceneInfoData` | Legacy dict moved to `scene_info_dict()` |

## Behavioral notes

1. **`ToolRegistry()`** with no arguments still loads `scene_info` (+ alias
   `get_scene_info`).
2. **`ToolRegistry(tools={})`** is still an empty registry.
3. **`ToolRegistry(tools={name: ToolDefinition(...)})`** still works;
   definitions are wrapped as `CallableTool`.
4. **`registry.call` / `tool.invoke`** remain; tools also expose `execute`.
5. **`registry.require` now returns a `Tool`**, not a `ToolDefinition`.
   Both support `.invoke(**kwargs)`.
6. **Bridge success payloads** are always `dict` (JSON-ready), including
   when tools return dataclasses — serialization happens in `LocalBridge`.
7. **`SceneInfoTool` requires a collector** when executed; the add-on
   default registry binds `collect_scene_info`.

## Testing updates

- Prefer patching / injecting `collect_scene_info` or a lambda collector
  over patching legacy `scene_info` dict helpers.
- Use `build_container(scene_collector=...)` for integration-style unit
  tests without Blender.

## Install path

Because models and tools live in `core/`, Blender must be able to import
`core` (sibling of `blender_addon`). See [installation.md](installation.md).

## Version bump

Add-on `bl_info["version"]` → `(0, 2, 0)` to mark the architecture refactor
without changing the milestone-1 user-facing button behavior.
