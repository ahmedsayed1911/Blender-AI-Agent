"""Milestone 14 Phase L generalization check.

Runs prompts that were NOT used to design the architecture and asserts they
compose, render, and export without any new object-specific generator. Both
cases run in ONE Blender session.

Blender's bundled Python has no HTTP client, so the planner cannot be called
from inside Blender. Structures are proposed on the host by
``scripts/plan_structures.py`` and passed in via ``--structures <file>``;
without that file the run falls back to deterministic recipes and says so.
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

import bpy

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from blender_addon.tools import _build_default_registry
from core.serialization import to_json_compatible
from general_3d_engine import (
    build_structural_quality_report, match_family, place_components,
    resolve_structure,
)
from general_3d_engine.adapter import blueprint_from_specification
from generation_engine.compiler import compile_blueprint
from generation_engine.validation import validate_blueprint

# Deliberately absent from the recipe keyword lists, so match_family() must
# return None for both and the planner has to supply the structure.
UNSEEN_PROMPTS = (
    ("rocket", "Create a stylized rocket with fins and three engines."),
    ("windmill", "Create a rustic windmill with a tower and four blades."),
)


def _load_structures() -> dict:
    argv = sys.argv
    if "--structures" in argv:
        path = Path(argv[argv.index("--structures") + 1])
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    print("PLANNER_STRUCTURES_MISSING=1")
    return {}


def main():
    registry = _build_default_registry()
    initial = {obj.name for obj in bpy.context.scene.objects}
    structures = _load_structures()

    for index, (label, prompt) in enumerate(UNSEEN_PROMPTS, start=1):
        job, revision = f"job-gen{index}", f"rev-gen{index}"
        payload = structures.get(label)
        # The architectural claim under test: no recipe covers these prompts,
        # so nothing but the planner can be supplying their structure.
        assert match_family(prompt) is None, (
            f"{label}: prompt matches an existing recipe, so it does not test "
            "generalization"
        )
        resolution = resolve_structure(prompt, payload)
        assert resolution.source == "planner", (
            f"{label}: structure came from {resolution.source}, not the "
            f"planner ({resolution.planner_rejected_reason})"
        )
        specification = resolution.specification
        placements, _ = place_components(specification)
        structural = build_structural_quality_report(specification, placements)

        blueprint = blueprint_from_specification(
            specification, revision_id=revision
        )
        assert validate_blueprint(blueprint).valid, f"{label}: invalid blueprint"

        plan = compile_blueprint(
            blueprint, render_preview=True, job_id=job, revision_id=revision,
            refinement_level="refined",
        )
        topology, names, render_result = [], [], None
        for step in plan.steps:
            payload_out = to_json_compatible(
                registry.call(step.tool_name, **step.arguments)
            )
            if step.tool_name.startswith("create_") \
                    and "vertex_count" in payload_out:
                topology.append(payload_out)
                names.append(payload_out["name"])
            if step.tool_name == "render_preview":
                render_result = payload_out

        export = to_json_compatible(registry.call(
            "export_glb", output_name=f"m14-gen-{label}",
            plan_id=blueprint.blueprint_id, object_names=names,
            include_materials=True, include_cameras=False,
            include_lights=False, apply_transforms=True,
        ))

        assert render_result and render_result["success"]
        assert Path(render_result["output_path"]).is_file()
        assert Path(export["output_path"]).is_file()
        assert set(export["object_names"]) == set(names)
        assert initial <= {obj.name for obj in bpy.context.scene.objects}

        print(f"M14_GEN_CASE={label}")
        print(f"  prompt={prompt}")
        print(f"  structure_source={resolution.source}")
        print(f"  planner_rejected={resolution.planner_rejected_reason}")
        print(f"  family={specification.family.value}")
        print(f"  patterns={list(specification.patterns_used)}")
        print(f"  components={len(specification.components)}")
        print(f"  component_ids={sorted(c.component_id for c in specification.components)}")
        print(f"  materials={list(blueprint.material_roles)}")
        print(f"  vertices={sum(i['vertex_count'] for i in topology)}")
        print(f"  loose={sum(i.get('loose_elements', 0) for i in topology)}")
        print(f"  non_manifold={sum(i.get('non_manifold_count', 0) for i in topology)}")
        print(f"  structurally_valid={structural.structurally_valid}")
        print(f"  render={render_result['output_path']}")
        print(f"  glb={export['output_path']}")
        print(f"  glb_nodes={export['metadata']['node_count']}")

    print("M14_GENERALIZATION_VALIDATION=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
