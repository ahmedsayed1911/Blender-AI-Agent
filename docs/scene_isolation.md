# Revision-scoped scene isolation

A long-running Blender bridge accumulates every successful generation. Before
Milestone 14 this meant the second render in a session showed the first
subject too, and regenerating the same object collided on names — so demos
required restarting Blender.

## What isolation does

`isolate_revision_render` (`core/tools/isolation.py`) toggles `hide_render`
only. It never deletes anything.

* owned objects whose `baa_revision_id` matches the current revision are shown;
* owned objects from **any other revision** are hidden;
* unowned objects (factory content, the revision's lights, the camera) are
  hidden only when `hide_unowned_objects` is true, and never when named in
  `always_visible_object_names`.

The allowlist exists because generation lights and cameras carry no ownership
metadata. Hiding every unowned object without it produces a black render.

The tool is emitted just before rendering, and only for revisioned jobs:
the legacy standalone path builds objects with `create_primitive`, which
stamps no ownership, so isolating there would blank the frame.

## Names are revision-scoped

Collections, materials, and lights carry a revision suffix
(`GeneratedSubject_<revision_id>`, `GenSteel_<revision_id>`,
`GenerationKey_<revision_id>`). Mesh objects carry a short 8-character hash
token instead of the full id, because object names cap at 63 characters and a
truncated full id would collide between components.

Unscoped names remain the default: `with_generated_names(blueprint)` without a
`revision_id` behaves exactly as before.

## Rollback

`hide_render` is captured in the design transaction snapshot
(`_RollbackState.render_visibility`) and restored by `rollback_to`, so a failed
job leaves visibility exactly as it found it.

## Adding a tool: two registries

A new MCP tool must be registered in **both** registries or jobs fail at
execution with `Unknown or unavailable tool`:

* `core/di.py::build_registry` — used by the Blender add-on to execute tools;
* `mcp_server/tools.py::_default_registry` — used by the MCP server, which is
  what `validate_design_plan` checks the plan against.

A running Blender bridge builds its registry at startup, so it must be
restarted after adding a tool. To avoid disturbing an interactive Blender,
start a private headless bridge on another port and point the backend at it
with `BAA_BLENDER_PORT` (both sides read the same variable).

This bites twice, in two different ways, and the error text tells them apart:

* `Unknown or unavailable tool: X` during plan validation means the **MCP
  server** registry is missing the tool — fix `mcp_server/tools.py`.
* `Error executing tool X: KeyError: "Unknown tool 'X'..."` means the plan
  validated but the **Blender bridge** is stale — restart the bridge. The
  design transaction rolls back cleanly when this happens
  (`rollback_verified=True`), so no partial geometry is left behind.

## Validation

```powershell
& "<BLENDER_EXECUTABLE>" --background --factory-startup `
  --python "tests/blender/validate_scene_isolation_m14.py"
```

Generates dragon, spider, then **dragon again** in one session and asserts each
render sees only its own revision, that earlier subjects are hidden rather than
deleted, and that factory objects survive.
