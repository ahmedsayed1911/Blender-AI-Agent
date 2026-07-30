# General 3D engine

Milestone 14 makes generation compositional. Instead of one generator per
noun, an object is described as semantic components assembled from a small,
bounded grammar of reusable structural patterns.

```
Prompt
  -> family match (deterministic keywords) or structure planner (Qwen)
  -> bounded composition patterns
  -> ObjectSpecification (semantic components, no coordinates)
  -> placement, grounding, attachment repair
  -> GenerationBlueprint  (the existing type)
  -> geometry_engine -> controlled MCP tools -> Blender
```

Pure Python, no `bpy`, and no executable geometry descriptions anywhere in
this layer.

## Why there is no SwordGenerator

Every object goes through one function,
`general_3d_engine.builder.build_from_requests`. A "recipe" is *data*: an
ordered list of `PatternRequest` values naming which pattern to invoke with
which bounded parameters. Adding an object kind means adding data, or letting
the planner propose it — never a new code path.

The seven patterns in `grammar.py` are the whole vocabulary:

| Pattern | Produces |
|---|---|
| `single` | one part (blade, lid, roof, cockpit) |
| `axial_body` | the dominant central mass others attach to |
| `bilateral_appendages` | mirrored left/right pairs (wings, arms, legs) |
| `radial_appendages` | parts distributed around an axis (engines, turrets) |
| `stacked_sections` | tiers stacked upward (tower storeys) |
| `segmented_chain` | a tapering run of linked segments (barrels, necks) |
| `repeated_band` | evenly spaced repeats along a line (bands, windows) |

## Structure planner

`planner.py` asks Qwen for structure only, under a strict JSON schema with
`additionalProperties: false`, enum-constrained patterns, geometry hints,
materials, attachments, and families. It cannot emit Python, bpy, operators,
MCP calls, or filesystem paths — there is no field that would carry them.

Everything it returns is validated and clamped: sizes to
`[MIN_RELATIVE_DIMENSION, MAX_RELATIVE_DIMENSION]`, counts to the per-pattern
maximum, dangling parents reattached to the root, duplicate roles dropped,
unknown materials mapped onto the allowlist. `count` is a **required** field
because leaving it optional silently defaulted to 1 and turned "three engines"
into one engine.

### Policy decides the source

`resolver.py`:

* a prompt whose keywords identify a known family uses that family's
  deterministic recipe, so familiar objects stay reproducible;
* anything else uses the validated planner structure — this is what lets the
  system build objects nobody wrote a recipe for;
* a malformed or unsafe proposal degrades to a deterministic recipe rather
  than failing the job.

Keyword matching is word-boundary based and uses object nouns only. Part names
like "blade" are deliberately excluded: substring matching made "a windmill
with four blades" resolve to a sword.

## Safety limits

`limits.py` caps components (56), hierarchy depth (6), repeats (12), chain
segments (8), stack sections (6), radial count (12), symmetry expansions (16),
pattern requests (24), geometry operations (120), and estimated
vertices/faces (200k). All sit below the existing blueprint, object, and
geometry-operation ceilings.

## Structural validation, not artistic judgement

`validation.py` reports single-root, cycle, unknown-parent, out-of-range
proportion, symmetry-group, ground-penetration, floating, zero-size, and
disconnected-component findings. `StructuralQualityReport.artistic_quality_assessed`
is always `False` — nothing here measures whether an object looks good.

A part counts as disconnected only when it touches *nothing* in the object.
Distance from its declared parent is not the test: a robot foot parents to the
pelvis but is physically bridged by the thigh and shin.

Two deterministic repairs run during placement:

* **attachment snap** — a part touching nothing is translated until its box
  meets its parent, carrying its descendants. Grounded parts are never moved.
* **grounding normalization** — an object declaring ground contact is seated
  exactly on `z=0`; one that does not is only lifted out of floor penetration.

## Materials and camera

`materials.py` maps semantic roles (steel, leather, stone, glass, emissive, …)
onto fixed base-colour/roughness/metallic triples with alias resolution and a
safe default. No external textures, no shader graphs.

`camera.py` picks a framing preset from the family plus measured proportions,
so a tall sword, a wide spaceship, and a building are each framed usefully.

## Animation

General objects support `turntable_360` and `camera_orbit`; products may also
use `product_reveal`. `creature_idle` stays restricted to the creature domain
because it drives semantic body parts that a general object does not have.

## Validation

```powershell
& "<BLENDER_EXECUTABLE>" --background --factory-startup `
  --python "tests/blender/validate_general_objects_m14.py" -- robot --video
```

Accepts `sword`, `robot`, `spaceship`, `castle`; `--video` adds an MP4.

Generalization uses prompts absent from every keyword list. Blender's bundled
Python has no HTTP client, so structures are planned on the host first:

```powershell
python scripts/plan_structures.py structures.json `
  "rocket=Create a stylized rocket with fins and three engines."
& "<BLENDER_EXECUTABLE>" --background --factory-startup `
  --python "tests/blender/validate_generalization_m14.py" -- --structures structures.json
```

That validator asserts `match_family()` returns `None` for each prompt and
that the resolved structure came from the planner, so it cannot silently pass
on a recipe.
