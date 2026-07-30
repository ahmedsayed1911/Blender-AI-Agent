# Controlled Geometry Engine

Milestone 11 adds a pure-Python geometry planning layer between semantic
generation blueprints and Blender Tools:

`GenerationBlueprint -> GeometrySpecification -> SkeletonGraph ->
GeometryPlan -> confirmed MCP calls -> Blender -> topology report`

The package never imports Blender, FastMCP, FastAPI, or frontend code. It
defines semantic skeleton nodes and edges, allowlisted cross-section profiles,
attachments, continuity constraints, refinement levels, complexity estimates,
topology reports, quality reports, and bounded repair mappings.

## Refinement levels

- `blockout`: eight-sided sections and simple shading.
- `refined`: twelve-sided sections and controlled smoothing.
- `presentation`: sixteen-sided sections and bounded refinement modifiers.

The API and Web Studio accept only these names. Users and models cannot submit
numeric mesh complexity. Server limits bound operations, path/profile points,
vertices, faces, subdivision, and execution time.

## Controlled profiles and Tools

Profiles are limited to circular, elliptical, rounded rectangular, tapered
rectangular, and truncated conical forms. Three automatically discovered MCP
Tools implement the current needs:

- `create_profiled_segment` creates bounded three-ring mesh segments.
- `create_polyline_tube` creates bounded tubes along validated point paths.
- `create_lathed_profile` creates rotationally symmetric product parts.

Each Tool requires explicit plan, job, revision, component, and semantic-role
ownership. Created object and mesh datablocks receive those identifiers. Each
Tool rejects non-finite values, excessive resolution, unknown properties,
duplicate names, degenerate paths, and unsupported profiles. All three are
write operations, require confirmation, and are unsafe to parallelize.

No join, boolean, merge, arbitrary modifier, BMesh, Geometry Nodes, source-code,
or arbitrary operator Tool is provided.

## Domain use

The desk-lamp generator uses lathed base, shade, and bulb housing components,
rounded profiled arms, and a controlled cable path. The stylized-creature
generator uses overlapping chest/abdomen/rear masses, a curved neck and tail,
profiled head and jaw, paired horn paths, dorsal forms, and upper/lower/paw limb
chains.

These are improved procedural models. They are not professional sculptures,
not realistic anatomy, and their topology is not guaranteed game-ready.

## Topology and artifacts

Blender reports vertex, edge, face, loose-element, non-manifold, and degenerate
face counts for every generated mesh. The platform persists:

- geometry specification JSON;
- geometry plan JSON;
- geometry quality report JSON;
- topology report JSON;
- PNG, GLB, and revision manifest artifacts.

GLB export remains explicit-name and plan-owned. Factory and unrelated objects
are not exported.

## Validation

Run pure tests with `python -m pytest -q`. Run real factory-startup checks with:

```powershell
& "<BLENDER_EXE>" --background --factory-startup --python `
  "<PROJECT>\tests\blender\validate_geometry_m11.py" -- lamp
& "<BLENDER_EXE>" --background --factory-startup --python `
  "<PROJECT>\tests\blender\validate_geometry_m11.py" -- creature
```
