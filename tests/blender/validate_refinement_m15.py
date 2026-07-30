"""Real Blender validation for Milestone 15 shape refinement.

Builds a refined object, executes the owned plan, and reports deterministic
before/after metrics against the Milestone 14 unrefined equivalent. Several
cases can be run in one Blender session to also exercise render isolation.
"""

from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path

import bpy

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from blender_addon.tools import _build_default_registry
from core.serialization import to_json_compatible
from general_3d_engine import resolve_structure
from general_3d_engine.adapter import blueprint_from_specification
from generation_engine.compiler import compile_blueprint
from geometry_engine import build_geometry_specification, compile_geometry_plan
from shape_refinement_engine.pipeline import build_refined_plan

CASES = {
    "castle2": "Create a fortified medieval castle with a central keep, four corner towers, thick walls, battlements, a deep arched gatehouse, stepped stone foundation and slate roofs.",
    "watchtower": "Create a fantasy watchtower with a faceted stone shaft, external ledges, arched windows, a readable entrance, an upper observation level and a pointed roof.",
    "dragon": "Create a high-detail stylized dark fantasy dragon with wings, horns and a long tail.",
    "sword": "Create a medieval longsword with a steel blade, leather grip and decorated crossguard.",
    "robot": "Create a futuristic battle robot with armored shoulders and glowing eyes.",
    "spaceship": "Create a small sci-fi spaceship with cockpit, wings, engines and landing gear.",
    "castle": "Create a fantasy castle with towers, walls and a large gate.",
}


def _structures() -> dict:
    argv = sys.argv
    if "--structures" in argv:
        path = Path(argv[argv.index("--structures") + 1])
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    return {}


def _execute(registry, steps):
    topology, names, render = [], [], None
    for step in steps:
        payload = to_json_compatible(
            registry.call(step.tool_name, **step.arguments)
        )
        if step.tool_name.startswith("create_") and "vertex_count" in payload:
            topology.append(payload)
            names.append(payload["name"])
        if step.tool_name == "render_preview":
            render = payload
    return topology, names, render


def main():
    case = next((a for a in sys.argv if a in CASES), None)
    prompt = None
    if case is None:
        # An unseen prompt supplied on the command line.
        if "--prompt" in sys.argv:
            case = sys.argv[sys.argv.index("--label") + 1] \
                if "--label" in sys.argv else "unseen"
            prompt = sys.argv[sys.argv.index("--prompt") + 1]
        else:
            case = "sword"
    if prompt is None:
        prompt = CASES[case]

    budget = "high"
    if "--budget" in sys.argv:
        budget = sys.argv[sys.argv.index("--budget") + 1]

    registry = _build_default_registry()
    initial = {obj.name for obj in bpy.context.scene.objects}
    structures = _structures()

    timings = {}
    creature = case == "dragon" or "--creature" in sys.argv
    before_job, before_revision = f"job-{case}-before", f"rev-{case}-before"
    after_job, after_revision = f"job-{case}-after", f"rev-{case}-after"

    if creature:
        # Creatures come from the anatomy engine, not general composition.
        from general_3d_engine.models import ObjectFamily
        from generation_engine import (
            build_default_generator_registry, parse_generation_intent,
            with_generated_names,
        )
        from general_3d_engine.layout import compile_to_component_nodes as _unused  # noqa: F401

        intent = parse_generation_intent(prompt)
        creature_registry = build_default_generator_registry()
        specification = None
        family = ObjectFamily.CREATURE
        object_id = "dragon-creature"
    else:
        resolution = resolve_structure(prompt, structures.get(case))
        specification = resolution.specification
        family = specification.family
        object_id = specification.object_id

    # --- BEFORE: the Milestone 14 unrefined pipeline -----------------------
    started = time.monotonic()
    if creature:
        before_blueprint = with_generated_names(
            creature_registry.build_blueprint(intent),
            revision_id=before_revision,
        )
    else:
        before_blueprint = blueprint_from_specification(
            specification, revision_id=before_revision
        )
    before_geometry = compile_geometry_plan(
        build_geometry_specification(before_blueprint, "refined"),
        before_blueprint, plan_id=before_blueprint.blueprint_id,
        job_id=before_job, revision_id=before_revision,
    )
    before_plan = compile_blueprint(
        before_blueprint, render_preview=True, job_id=before_job,
        revision_id=before_revision, refinement_level="refined",
    )
    before_topology, before_names, before_render = _execute(
        registry, before_plan.steps
    )
    timings["before_total_s"] = round(time.monotonic() - started, 2)
    before_png = Path(before_render["output_path"])
    before_kept = before_png.with_name(f"m15-{case}-before.png")
    before_kept.write_bytes(before_png.read_bytes())

    # --- AFTER: the Milestone 15 refined pipeline --------------------------
    started = time.monotonic()
    if creature:
        from shape_refinement_engine.pipeline import build_refined_plan_for_nodes

        after_blueprint = with_generated_names(
            creature_registry.build_blueprint(intent),
            revision_id=after_revision,
        )
        from shape_refinement_engine.refiner import ATTACHMENT_LENGTH

        build = build_refined_plan_for_nodes(
            after_blueprint.component_graph.nodes,
            blueprint=after_blueprint, family=family, object_id=object_id,
            job_id=after_job, revision_id=after_revision, budget=budget,
            convention=ATTACHMENT_LENGTH,
        )
    else:
        build = build_refined_plan(
            specification, job_id=after_job, revision_id=after_revision,
            budget=budget,
        )
    timings["refinement_planning_s"] = round(time.monotonic() - started, 2)

    started = time.monotonic()
    after_topology, after_names, after_render = _execute(
        registry, build.plan.steps
    )
    timings["after_execution_s"] = round(time.monotonic() - started, 2)
    after_png = Path(after_render["output_path"])
    after_kept = after_png.with_name(f"m15-{case}-after.png")
    after_kept.write_bytes(after_png.read_bytes())

    export = to_json_compatible(registry.call(
        "export_glb", output_name=f"m15-{case}",
        plan_id=build.blueprint.blueprint_id, object_names=after_names,
        include_materials=True, include_cameras=False,
        include_lights=False, apply_transforms=True,
    ))

    # Ownership and isolation.
    for name in after_names:
        obj = bpy.data.objects[name]
        assert obj.get("baa_owned") is True, f"{name} is not owned"
        assert obj.get("baa_revision_id") == after_revision, f"{name} wrong revision"
        assert not obj.hide_render, f"{name} hidden from its own render"
    for name in before_names:
        assert bpy.data.objects[name].hide_render, \
            "the unrefined revision is still renderable"
    assert set(export["object_names"]) == set(after_names)
    assert initial <= {obj.name for obj in bpy.context.scene.objects}
    assert Path(export["output_path"]).is_file()

    def totals(items, key):
        return sum(int(item.get(key, 0)) for item in items)

    refinement = build.refinement
    print("M15_CASE=", case)
    print("M15_PROMPT=", prompt)
    print("M15_STRUCTURE_SOURCE=", "anatomy_engine" if creature else resolution.source)
    print("M15_FAMILY=", getattr(family, "value", family))
    print("M15_POLICY=", refinement.policy)
    print("M15_BUDGET=", refinement.budget.value)
    print("M15_PRIMARY_FORMS=", refinement.primary_count)
    print("M15_SECONDARY_FORMS=", refinement.secondary_count)
    print("M15_TERTIARY_DETAILS=", refinement.tertiary_count)
    print("M15_TRANSITIONS=", len(refinement.transitions))
    print("M15_SILHOUETTE_FINDINGS=", len(build.silhouette_before.findings))
    print("M15_SILHOUETTE_REPAIRS=", list(build.silhouette_repairs))
    print("M15_BEFORE_OBJECTS=", len(before_names))
    print("M15_AFTER_OBJECTS=", len(after_names))
    print("M15_BEFORE_OPERATIONS=", len(before_geometry.operations))
    print("M15_AFTER_OPERATIONS=", len(build.geometry_plan.operations))
    print("M15_BEFORE_VERTICES=", totals(before_topology, "vertex_count"))
    print("M15_AFTER_VERTICES=", totals(after_topology, "vertex_count"))
    print("M15_BEFORE_FACES=", totals(before_topology, "face_count"))
    print("M15_AFTER_FACES=", totals(after_topology, "face_count"))
    print("M15_AFTER_LOOSE=", totals(after_topology, "loose_elements"))
    print("M15_AFTER_NON_MANIFOLD=", totals(after_topology, "non_manifold_count"))
    print("M15_BEFORE_PNG=", str(before_kept))
    print("M15_AFTER_PNG=", str(after_kept))
    print("M15_GLB=", export["output_path"])
    print("M15_GLB_BYTES=", export["metadata"]["file_size"])
    print("M15_GLB_NODES=", export["metadata"]["node_count"])
    print("M15_TIMINGS=", json.dumps(timings))
    print("M15_REFINEMENT_VALIDATION=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
