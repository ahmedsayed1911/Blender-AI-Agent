# Anatomy engine

Milestone 13 removes the fixed quadruped-creature bottleneck. Before it, every
creature prompt ("dragon", "spider", "monster") compiled to one hardcoded
component list, so different prompts produced the same topology.

The `anatomy_engine` package inserts a semantic anatomy layer that decides
*what parts a creature has* before any coordinates are computed:

```
Prompt
  -> GenerationIntent            (subtype selects the anatomy archetype)
  -> build_anatomy_graph()       what parts exist and how they connect
  -> compile_anatomy_to_components()   parametric placement -> ComponentNode
  -> GenerationBlueprint         (existing)
  -> geometry_engine             (existing, unchanged)
  -> controlled MCP geometry tools -> Blender
```

It is pure Python with no `bpy` import, and adds no new MCP tools: the existing
`create_profiled_segment`, `create_polyline_tube`, and `create_lathed_profile`
represent every anatomy part, wings included.

## Archetypes

`subtype` on `GenerationIntent` selects an archetype; `category` stays
`quadruped_creature`, so domain policy and the web API are unchanged. The
archetype is resolved deterministically from the prompt by
`classify_archetype()`, and an archetype supplied by the model is corrected by
deterministic policy exactly like domain and category already are.

| Archetype | Legs | Wings | Distinctive parts |
|---|---|---|---|
| `quadruped_beast` | 4 | no | horns, dorsal spines, tail |
| `dragon` | 4 | yes | neck chain, wing membranes, spines, long tail |
| `spider` | 8 | no | mandibles, four eyes, two body sections |
| `serpent` | 0 | no | long tail chain, jaw |
| `biped_monster` | 2 + 2 arms | no | ears, hands (arms do not touch the ground) |

Each archetype is a small declarative `ArchetypeTemplate` of counts and scale
knobs in `anatomy_engine/archetypes.py` — never coordinates. Structural
diversity comes from those counts plus the shared placement engine in
`anatomy_engine/layout.py`.

## Safety limits

`validate_anatomy_specification()` enforces a single root, no cycles, known
parents, valid symmetry groups, and hard caps: `MAX_NODES=60`,
`MAX_APPENDAGES=10`, `MAX_SEGMENTS_PER_CHAIN=6`,
`MAX_SURFACE_FEATURE_COUNT=8`. These sit below the existing blueprint
(`max_nodes=64`), object (`max_objects=80`), and geometry operation
(`max_operations=160`) limits. The model never supplies geometry, code, or
Blender operators — only an archetype name from a fixed allowlist.

## Placement conventions

`ComponentNode.dimensions` is `(cross_x, cross_y, length)`. Segment length is
derived from the attachment-point-to-location distance, so `dimensions[0..1]`
must stay cross-section sized; putting part-sized values there produces slabs
and trips blueprint connectivity validation.

Legs derive their vertical span from the stance height so terminals rest
exactly on `z=0`; arms hang instead and are not ground-tagged.

## Animation discovery

`anatomy_engine/layout.py` tags nodes with `idle_torso`, `idle_head`, and
`idle_tail` in `validation_rules`. `animation_engine` selects
`creature_idle` motion targets from those tags rather than from hardcoded
component ids, so idle animation works for any archetype. The tags are kept
mutually exclusive per node because `create_creature_idle_animation` rejects
overlapping target groups, and every archetype is guaranteed at least one
`idle_tail` node (the rear body section when there is no literal tail).

## Repeated generations in one Blender session

Generated collections, materials, and lights are revision-scoped
(`GeneratedSubject_<revision_id>`, `GenSkinPrimary_<revision_id>`,
`GenerationKey_<revision_id>`, ...) so successive jobs against a long-running
Blender bridge do not collide. Previously the fixed names meant only the first
generation per Blender session succeeded — `create_collection` and
`create_material` both reject duplicates. The camera stays `GenerationCamera`
because `set_camera` is idempotent and framing and animation reference it by
name.

Mesh object names remain deterministic and unscoped
(`DragonCreature_Torso`), which keeps exported GLB node names clean.

**Run one generation per Blender session.** A successful generation
deliberately leaves its objects in the scene (only failed transactions roll
back), and every subject is staged at the same `x + 20` offset by `_stage()`
in `generation_engine/generators.py`. So a second generation in the same
session either collides on object names (same archetype) or renders every
accumulated subject stacked on top of the previous one (different archetype).

The GLB is unaffected either way — `export_glb` filters to blueprint-owned
meshes, so it always contains exactly the current subject. It is the PNG
preview and MP4 that capture the whole scene. Restart the bridge
(`tests\blender\run_bridge_runtime.py`) between takes.

## Validation

```powershell
& "<BLENDER_EXECUTABLE>" --background --factory-startup `
  --python "tests/blender/validate_anatomy_m13.py" -- dragon
```

Accepts `dragon`, `spider`, `serpent`, or `biped`. The script asserts clean
topology, ownership, PNG, GLB, and a `creature_idle` MP4 with real component
motion. Pure-Python coverage lives in `tests/unit/test_anatomy_engine.py`.
