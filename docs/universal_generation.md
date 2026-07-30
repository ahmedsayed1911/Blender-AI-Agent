# Universal generation foundation

Milestone 5 adds a pure-Python `generation_engine` between Qwen intent
extraction and the existing confirmed MCP execution runtime.

The flow is:

`GenerationIntent -> GeneratorRegistry -> GenerationBlueprint ->
ComponentGraph -> validated DesignPlan -> confirmation -> MCP -> Blender`

The engine imports neither `bpy`, Blender add-on modules, nor FastMCP.
Generators produce semantic data and compile it only into registered,
schema-validated Tools.

Implemented domains:

- `interior_environment`: retained through the existing design-intelligence
  adapter and runner.
- `hard_surface_product`: Phase 1 desk-lamp implementation. Bottle, speaker,
  and storage-crate categories are declared but intentionally rejected until
  implemented.
- `stylized_creature`: controlled quadruped procedural blockout.

No generator may contain source-code strategies, model-generated imports, raw
Python, raw `bpy`, arbitrary operators, external assets, or unrestricted file
output.

Phase 2 adds two constrained owned-geometry Tools:

- `create_tapered_segment`: bounded cone/capsule-like segments identified by
  an explicit plan owner.
- `add_controlled_subdivision`: levels 1–2, owned mesh objects only.

Product and creature subjects use an isolated staging zone so preserved
factory objects remain outside the final camera frame.

Run a confirmed proof:

```powershell
python run_generation_demo.py "Create a stylized modern desk lamp" --yes
python run_generation_demo.py "Create a stylized horned quadruped creature" --yes
```
