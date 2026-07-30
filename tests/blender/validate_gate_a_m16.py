"""Milestone 16 Gate A acceptance run in real Blender.

Regenerates an acceptance subject at Presentation quality and reports every
deterministic signal beside the render: structural validation, architectural
features, articulation readiness, topology, ownership, revision isolation and
export validity. The read-only vision critic is scored separately; nothing
here depends on it.

    blender --background --factory-startup --python tests/blender/validate_gate_a_m16.py -- <case>

Cases are listed in ``CASES``. ``--label`` plus ``--prompt`` runs an unseen
prompt through the same path.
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
from general_3d_engine import (
    ObjectFamily, build_structural_quality_report, resolve_structure,
    validate_object_specification,
)
from general_3d_engine.architecture_validation import (
    evaluate_architecture_features,
)
from general_3d_engine.layout import place_components
from shape_refinement_engine.pipeline import (
    build_refined_plan, build_refined_plan_for_nodes,
)
from shape_refinement_engine.refiner import ATTACHMENT_LENGTH

CASES = {
    "sword": "Create a medieval longsword with a steel blade, leather grip and decorated crossguard.",
    "robot": "Create a futuristic battle robot with armored shoulders and glowing eyes.",
    "spaceship": "Create a small sci-fi spaceship with cockpit, wings, engines and landing gear.",
    "castle": "Create a fortified medieval castle with a central keep, four corner towers, thick walls, battlements, a deep arched gatehouse, stepped stone foundation and slate roofs.",
    "watchtower": "Create a fantasy watchtower with a faceted stone shaft, external ledges, arched windows, a readable entrance, an upper observation level and a pointed roof.",
    "dragon": "Create a high-detail stylized dark fantasy dragon with wings, horns and a long tail.",
}

# Creatures come from the anatomy engine rather than general composition.
CREATURE_CASES = {"dragon"}

# Which framings to render per case. A winged creature is rendered twice
# because span framing and body framing answer different questions.
FRAMINGS = {"dragon": ("creature_body_focus", "creature_full_span")}


def _argument(flag: str, default=None):
    return (
        sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default
    )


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


def _totals(items, key):
    return sum(int(item.get(key, 0)) for item in items)


def _build(case, prompt, budget, preset, revision_id, job_id):
    """One Presentation build, general or anatomy-sourced."""
    if case in CREATURE_CASES:
        from generation_engine import (
            build_default_generator_registry, parse_generation_intent,
            with_generated_names,
        )

        blueprint = with_generated_names(
            build_default_generator_registry().build_blueprint(
                parse_generation_intent(prompt)
            ),
            revision_id=revision_id,
        )
        build = build_refined_plan_for_nodes(
            blueprint.component_graph.nodes, blueprint=blueprint,
            family=ObjectFamily.CREATURE, object_id=f"{case}-creature",
            job_id=job_id, revision_id=revision_id, budget=budget,
            convention=ATTACHMENT_LENGTH, camera_preset=preset,
        )
        return build, None, blueprint.component_graph.nodes

    resolution = resolve_structure(prompt)
    build = build_refined_plan(
        resolution.specification, job_id=job_id, revision_id=revision_id,
        budget=budget, camera_preset=preset,
    )
    return build, resolution, None


def main():
    case = next((a for a in sys.argv if a in CASES), None)
    prompt = _argument("--prompt")
    if case is None:
        case = _argument("--label", "sword") if prompt else "sword"
    prompt = prompt or CASES[case]
    budget = _argument("--budget", "presentation")

    registry = _build_default_registry()
    initial = {obj.name for obj in bpy.context.scene.objects}
    renders = PROJECT / "artifacts" / "m15_renders"
    renders.mkdir(parents=True, exist_ok=True)

    presets = FRAMINGS.get(case, (None,))
    timings, outputs = {}, []
    build = resolution = None
    names: list[str] = []
    topology: list[dict] = []

    for index, preset in enumerate(presets):
        tag = f"{case}" if preset is None else f"{case}-{preset}"
        revision_id, job_id = f"rev-a16-{tag}", f"job-a16-{tag}"
        started = time.monotonic()
        build, resolution, creature_nodes = _build(
            case, prompt, budget, preset, revision_id, job_id
        )
        timings[f"plan_{tag}_s"] = round(time.monotonic() - started, 2)

        started = time.monotonic()
        topology, names, render = _execute(registry, build.plan.steps)
        timings[f"execute_{tag}_s"] = round(time.monotonic() - started, 2)

        kept = Path(render["output_path"]).with_name(f"m16-{tag}-after.png")
        kept.write_bytes(Path(render["output_path"]).read_bytes())
        outputs.append(str(kept))

        # Ownership and revision isolation hold for every framing.
        for name in names:
            obj = bpy.data.objects[name]
            assert obj.get("baa_owned") is True, f"{name} is not owned"
            assert obj.get("baa_revision_id") == revision_id, \
                f"{name} carries the wrong revision"
            assert not obj.hide_render, f"{name} hidden from its own render"
        if index:
            # The earlier framing's revision must be hidden, not deleted.
            assert any(
                obj.get("baa_revision_id") == f"rev-a16-{case}-{presets[0]}"
                and obj.hide_render
                for obj in bpy.data.objects
            ), "the previous revision is still renderable"
        assert initial <= {obj.name for obj in bpy.context.scene.objects}, \
            "pre-existing scene objects were removed"

    export = to_json_compatible(registry.call(
        "export_glb", output_name=f"m16-{case}",
        plan_id=build.blueprint.blueprint_id, object_names=names,
        include_materials=True, include_cameras=False,
        include_lights=False, apply_transforms=True,
    ))
    assert set(export["object_names"]) == set(names)
    assert Path(export["output_path"]).is_file()

    refinement = build.refinement
    readiness = build.articulation_readiness
    articulation = build.articulation

    print("A16_CASE=", case)
    print("A16_PROMPT=", prompt)
    print("A16_BUDGET=", refinement.budget.value)
    print("A16_POLICY=", refinement.policy)
    print("A16_SOURCE=", "anatomy_engine" if resolution is None
          else resolution.source)
    print("A16_FRAMINGS=", json.dumps([p or "auto" for p in presets]))

    # --- structural / semantic validation ---------------------------------
    if resolution is not None:
        specification = resolution.specification
        structure = validate_object_specification(specification)
        placements, _ = place_components(specification)
        quality = build_structural_quality_report(specification, placements)
        print("A16_STRUCTURE_VALID=", structure.valid)
        print("A16_STRUCTURE_ERRORS=", json.dumps(list(structure.errors)))
        print("A16_COMPONENTS=", quality.component_count)
        print("A16_MAX_DEPTH=", quality.max_depth)
        print("A16_STRUCTURAL_QUALITY=", quality.structurally_valid)
        print("A16_DISCONNECTED=", json.dumps(
            list(quality.disconnected_component_ids)))
        print("A16_GROUND_PENETRATION=", json.dumps(
            list(quality.ground_penetration_ids)))
        print("A16_FLOATING=", json.dumps(list(quality.floating_component_ids)))
        print("A16_PATTERNS_USED=", json.dumps(list(specification.patterns_used)))
        print("A16_FAMILY=", specification.family.value)
        print("A16_PRIMITIVE_FALLBACK=", resolution.source ==
              "deterministic_fallback")

        # --- architectural features ---------------------------------------
        if specification.family is ObjectFamily.ARCHITECTURE:
            features = evaluate_architecture_features(specification)
            print("A16_ARCH_SATISFIED=", features.satisfied)
            print("A16_ARCH_FINDINGS=", json.dumps(list(features.findings)))
            print("A16_ARCH_REPORT=", json.dumps({
                "wall_thickness_ratio": features.wall_thickness_ratio,
                "wall_applicable": features.wall_applicable,
                "opening_depth_ratio": features.opening_depth_ratio,
                "opening_count": features.opening_count,
                "merlon_count": features.merlon_count,
                "tower_stage_count": features.tower_stage_count,
                "roof_overhang_ratio": features.roof_overhang_ratio,
                "foundation_course_count": features.foundation_course_count,
                "has_entrance": features.has_entrance,
                "hierarchy_ratio": features.hierarchy_ratio,
                "hierarchy_applicable": features.hierarchy_applicable,
                "satisfied_count": features.satisfied_count,
            }))
    else:
        print("A16_COMPONENTS=", len(creature_nodes))
        print("A16_FAMILY=", ObjectFamily.CREATURE.value)

    # --- articulation readiness -------------------------------------------
    print("A16_ARTICULATION_READY=", readiness.ready)
    print("A16_ARTICULATION_REGIONS=", json.dumps(list(articulation.regions)))
    print("A16_ARTICULATION_MISSING=", json.dumps(
        list(readiness.missing_regions)))
    print("A16_ARTICULATION_WARNINGS=", json.dumps(list(readiness.warnings)))
    print("A16_ARTICULATION_JOINTS=", readiness.joint_count)
    print("A16_ARTICULATION_DRIVEN=", readiness.driven_components)
    print("A16_ARTICULATION_FRACTION=", readiness.driven_fraction)
    print("A16_ARTICULATION_MAP=", json.dumps([
        {
            "joint": joint.joint_id, "kind": joint.kind.value,
            "parent": joint.parent_region, "side": joint.side,
            "pivot": [round(value, 4) for value in joint.pivot],
            "members": joint.member_count,
            "limits": list(joint.rotation_limits_degrees),
        }
        for joint in articulation.joints
    ]))

    # --- refinement / topology --------------------------------------------
    print("A16_PRIMARY_FORMS=", refinement.primary_count)
    print("A16_SECONDARY_FORMS=", refinement.secondary_count)
    print("A16_TERTIARY_DETAILS=", refinement.tertiary_count)
    print("A16_TRANSITIONS=", len(refinement.transitions))
    print("A16_MEMBRANES=", len(refinement.membranes))
    print("A16_MEMBRANE_OUTLINE_POINTS=", json.dumps(
        [len(membrane.outline) for membrane in refinement.membranes]))
    print("A16_SILHOUETTE_FINDINGS=", len(build.silhouette_before.findings))
    print("A16_SILHOUETTE_REPAIRS=", json.dumps(list(build.silhouette_repairs)))
    print("A16_OBJECTS=", len(names))
    print("A16_OPERATIONS=", len(build.geometry_plan.operations))
    print("A16_VERTICES=", _totals(topology, "vertex_count"))
    print("A16_FACES=", _totals(topology, "face_count"))
    print("A16_LOOSE=", _totals(topology, "loose_elements"))
    print("A16_NON_MANIFOLD=", _totals(topology, "non_manifold_count"))

    print("A16_PNGS=", json.dumps(outputs))
    print("A16_GLB=", export["output_path"])
    print("A16_GLB_BYTES=", export["metadata"]["file_size"])
    print("A16_GLB_NODES=", export["metadata"]["node_count"])
    print("A16_TIMINGS=", json.dumps(timings))
    print("A16_VALIDATION=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
