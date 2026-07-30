# MCP usage

The FastMCP server is an external stdio process:

```powershell
python -m mcp_server.server
```

Clients normally spawn it automatically. Inspect the dynamic catalog and call
the read-only tool with:

```powershell
python -m mcp_client.smoke --tool scene_info
```

MCP `tools/list` is the catalog API. Tools come from `ToolRegistry`; there is
no manually maintained list. Canonical schemas and safety metadata are
propagated with each MCP tool.

The server reaches Blender through the loopback JSON-lines bridge configured
by `BAA_BLENDER_HOST`, `BAA_BLENDER_PORT`, and `BAA_BLENDER_TIMEOUT`.

The catalog is generated from `ToolRegistry`; there is no manual mutation-tool
list. Phase 1 mutations advertise write permission, scene mutation, no
parallel execution, and required confirmation.

Phase 2 discovery adds `add_bevel_modifier`, `set_smooth_shading`,
`create_collection`, `move_to_collection`, `aim_camera_at`,
`configure_render`, and `render_preview`. They are registered from the same
registry and require confirmation; no manually maintained server list exists.
