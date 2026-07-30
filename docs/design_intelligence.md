# Design Intelligence

Milestone 4 adds a pure-Python, deterministic interior-design layer. Qwen
extracts a strict `DesignIntent`; it does not produce primitive coordinates or
Blender code. Built-in runtime rules then resolve the style and room, place
semantic components, validate the 2D floor plan, score rule compliance, and
compile the result into the existing confirmed MCP Tools.

```text
Qwen DesignIntent -> built-in StyleProfile -> RoomSpecification
-> deterministic ComponentPlan -> layout validation -> safe DesignPlan
-> confirmation -> MCP execution -> semantic/render validation
```

Run an intelligent preview:

```powershell
python run_design_demo.py `
  "Create a Scandinavian living room with a sofa and coffee table" `
  --intelligent --render-preview
```

`--yes` is an explicit non-interactive approval. Without it, execution requires
an exact affirmative response.

Supported room types are `living_room`, `bedroom`, `office`, and
`coffee_shop`. Supported styles are `modern`, `scandinavian`, `industrial`,
and `minimalist`.

Configuration includes `BAA_DEFAULT_ROOM_WIDTH`,
`BAA_DEFAULT_ROOM_DEPTH`, `BAA_DEFAULT_ROOM_HEIGHT`,
`BAA_ROOM_MIN_DIMENSION`, `BAA_ROOM_MAX_DIMENSION`,
`BAA_MINIMUM_WALKWAY`, `BAA_LAYOUT_TOLERANCE`, `BAA_MAX_COMPONENTS`,
`BAA_MAX_GENERATED_OBJECTS`, `BAA_MAX_PLAN_STEPS`, and `BAA_LAYOUT_SEED`.

This is explainable rule-based design intelligence. It is not professional
architectural compliance, AI visual critique, or a substitute for local
building and accessibility standards.

Quality reports include component floor occupancy, free space, candidate
camera scores, projected screen coverage, approximate occlusion, foreground
dominance, recognizability, repairs, failed rules, and a minimum passing score.
