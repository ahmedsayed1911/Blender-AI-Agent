# Safe Design Generation

Milestone 3 Phase 1 builds primitive-only scenes without accepting or
executing model-generated code.

## Flow

Qwen receives automatically discovered MCP schemas and returns strict
`DesignPlan` JSON. Validation checks tool availability, write/confirmation
policy, exact arguments, dependencies, cycles, and the configured step limit.
The CLI displays the ordered plan before mutation.

```powershell
python run_design_demo.py "Create a simple modern room"
python run_design_demo.py "Create a simple modern room" --yes
```

Only `y`/`yes` approves interactive execution. `--yes` is an explicit
non-interactive approval; Ollama output can never confirm itself.

## Supported tools

- `create_primitive`: cube, plane, cylinder, sphere
- `transform_object`
- `duplicate_object` with independent object-data copy
- `rename_object`
- `create_material` with controlled Principled BSDF values
- `assign_material` with one deterministic material slot
- `create_light`: POINT, AREA, SUN
- `set_camera`
- `scene_info` for verification

Vectors contain exactly three finite numbers. Booleans, NaN, and infinities
are rejected; scale is strictly positive. Rotations use degrees publicly and
are converted to radians only inside Blender. Colors are normalized 0..1.

## Failure and rollback

Execution is sequential and stops on the first error. The Blender loopback
runtime records exact identities and mutable Phase 1 state before execution.
Internal compensation removes only newly tracked data and restores tracked
names, transforms, material slots, and the active camera. Success is reported
only when the restored snapshot compares equal. This is not a public delete
tool.

After success, `scene_info` verifies expected names, types, transforms within
tolerance, and preservation of pre-existing objects. Qwen receives only the
trusted execution and validation results for its final summary.

## Limits

There is no arbitrary Python or `bpy`, generic deletion, mesh-edit scripting,
Geometry Nodes, shader-node scripting, external assets, rendering, animation,
rigging, or multi-agent execution.

Phase 2 optionally adds controlled Eevee preview rendering with
`--render-preview`. It groups confirmation output into scene mutation, render
configuration, and file output sections. See `preview_rendering.md`.
# Semantic generation

Use `--intelligent` to replace LLM-generated primitive coordinates with strict
Qwen intent extraction and deterministic local layout/component compilation.
The confirmation display includes intent, assumptions, room specification,
layout score, and the exact safe execution steps. See
[Design intelligence](design_intelligence.md).
