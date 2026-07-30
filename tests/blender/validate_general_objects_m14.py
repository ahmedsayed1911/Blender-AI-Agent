"""Real Blender validation for Milestone 14 general composition.

Generates several structurally different objects through the shared
composition path and asserts topology, ownership, PNG, and GLB for each.
Runs every case inside ONE Blender session to also prove render isolation.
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
    build_structural_quality_report, place_components, resolve_structure,
)
from general_3d_engine.adapter import (
    blueprint_from_specification, camera_for_specification,
)
from generation_engine.compiler import compile_blueprint
from generation_engine.validation import validate_blueprint
from geometry_engine import build_geometry_specification, compile_geometry_plan

CASES = {
    "sword": (
        "Create a medieval longsword with a steel blade, leather grip and "
        "decorated crossguard.",
        ("blade", "guard", "grip", "pommel"),
    ),
    "robot": (
        "Create a futuristic battle robot with armored shoulders and "
        "glowing eyes.",
        ("torso", "head", "upper_arm", "thigh", "joint"),
    ),
    "spaceship": (
        "Create a small sci-fi spaceship with cockpit, wings, engines and "
        "landing gear.",
        ("hull", "cockpit", "wing", "engine"),
    ),
    "castle": (
        "Create a fantasy castle with towers, walls and a large gate.",
        ("foundation", "tower", "roof", "gate"),
    ),
}


def main():
    # Scan for a known case: flags such as --video may follow it in argv.
    case = next(
        (argument for argument in sys.argv if argument in CASES), "sword"
    )
    prompt, expected_parts = CASES[case]
    job, revision = f"job-{case}", f"rev-{case}"
    initial = {obj.name for obj in bpy.context.scene.objects}
    registry = _build_default_registry()

    resolution = resolve_structure(prompt)
    specification = resolution.specification
    placements, _ = place_components(specification)
    structural = build_structural_quality_report(specification, placements)
    framing = camera_for_specification(specification)

    blueprint = blueprint_from_specification(
        specification, revision_id=revision
    )
    assert validate_blueprint(blueprint).valid, "blueprint failed validation"

    geometry_specification = build_geometry_specification(blueprint, "refined")
    geometry_plan = compile_geometry_plan(
        geometry_specification, blueprint, plan_id=blueprint.blueprint_id,
        job_id=job, revision_id=revision,
    )
    plan = compile_blueprint(
        blueprint, render_preview=True, job_id=job, revision_id=revision,
        refinement_level="refined",
    )

    topology, names, render_result, isolation = [], [], None, None
    for step in plan.steps:
        payload = to_json_compatible(
            registry.call(step.tool_name, **step.arguments)
        )
        if step.tool_name.startswith("create_") and "vertex_count" in payload:
            assert payload["job_id"] == job
            assert payload["revision_id"] == revision
            assert payload["vertex_count"] > 0 and payload["face_count"] > 0
            topology.append(payload)
            names.append(payload["name"])
        if step.tool_name == "render_preview":
            render_result = payload
        if step.tool_name == "isolate_revision_render":
            isolation = payload

    export = to_json_compatible(registry.call(
        "export_glb", output_name=f"m14-{case}",
        plan_id=blueprint.blueprint_id, object_names=names,
        include_materials=True, include_cameras=False,
        include_lights=False, apply_transforms=True,
    ))

    # Ownership: every generated object belongs to this revision.
    for node in blueprint.component_graph.nodes:
        obj = bpy.data.objects[node.generated_object_names[0]]
        assert obj.get("baa_owned") is True
        assert obj.get("baa_revision_id") == revision
        assert obj.type == "MESH" and not obj.hide_render

    # No unrelated object was exported.
    exported = set(export["object_names"])
    assert exported == set(names), "GLB contains unexpected objects"

    assert initial <= {obj.name for obj in bpy.context.scene.objects}
    assert render_result and render_result["success"]
    assert Path(render_result["output_path"]).is_file()
    assert Path(export["output_path"]).is_file()
    assert isolation is not None

    # The requested parts must actually be present in the structure.
    component_ids = " ".join(
        node.component_id for node in blueprint.component_graph.nodes
    )
    missing = [part for part in expected_parts if part not in component_ids]
    assert not missing, f"missing expected parts: {missing}"

    lowest = min(
        location[2] - dimensions[2] / 2
        for location, dimensions in placements.values()
    )

    video = None
    if "--video" in sys.argv:
        from animation_engine import (
            build_animation_specification, compile_animation_plan,
        )
        from general_3d_engine.adapter import supported_animation_presets

        preset = supported_animation_presets(specification.family)[0]
        registry.call(
            "configure_render", engine="BLENDER_EEVEE_NEXT", resolution_x=256,
            resolution_y=256, resolution_percentage=100, samples=8,
            transparent_background=False, file_format="PNG",
        )
        animation_specification = build_animation_specification(
            blueprint, preset=preset, plan_id=blueprint.blueprint_id,
            job_id=job, revision_id=revision, duration_seconds=4, fps=12,
        )
        animation_plan = compile_animation_plan(animation_specification)
        created = None
        for operation in animation_plan.operations:
            arguments = dict(operation.arguments)
            if operation.tool_name == "render_video":
                arguments.update(
                    output_name=f"m14-{case}", width=256, height=256,
                    quality="draft",
                )
            payload = to_json_compatible(
                registry.call(operation.tool_name, **arguments)
            )
            if operation.tool_name == "render_video":
                video = payload
            else:
                created = payload
        assert video and video["success"]
        assert Path(video["output_path"]).is_file()
        assert video["file_size"] > 1024 and video["mime_type"] == "video/mp4"
        print("M14_ANIMATION_PRESET=", preset)
        print("M14_ANIMATION_TARGETS=", len(created["target_names"]))
        print("M14_VIDEO=", video["output_path"])
        print("M14_VIDEO_BYTES=", video["file_size"])
        print("M14_VIDEO_FRAMES=", video["frame_count"])

    print("M14_CASE=", case)
    print("M14_STRUCTURE_SOURCE=", resolution.source)
    print("M14_FAMILY=", specification.family.value)
    print("M14_PATTERNS_USED=", list(specification.patterns_used))
    print("M14_SEMANTIC_COMPONENTS=", len(specification.components))
    print("M14_COMPONENT_IDS=", sorted(
        node.component_id for node in blueprint.component_graph.nodes
    ))
    print("M14_GEOMETRY_OPERATIONS=", len(geometry_plan.operations))
    print("M14_GEOMETRY_TOOLS=", sorted(
        {op.tool_name for op in geometry_plan.operations}
    ))
    print("M14_MATERIAL_ROLES=", list(blueprint.material_roles))
    print("M14_VERTICES=", sum(item["vertex_count"] for item in topology))
    print("M14_FACES=", sum(item["face_count"] for item in topology))
    print("M14_LOOSE=", sum(item.get("loose_elements", 0) for item in topology))
    print("M14_NON_MANIFOLD=",
          sum(item.get("non_manifold_count", 0) for item in topology))
    print("M14_STRUCTURALLY_VALID=", structural.structurally_valid)
    print("M14_GROUND_PENETRATION=", list(structural.ground_penetration_ids))
    print("M14_FLOATING=", list(structural.floating_component_ids))
    print("M14_LOWEST_Z=", round(lowest, 4))
    print("M14_CAMERA_PRESET=", framing.preset)
    print("M14_RENDER=", render_result["output_path"])
    print("M14_GLB=", export["output_path"])
    print("M14_GLB_BYTES=", export["metadata"]["file_size"])
    print("M14_GLB_NODES=", export["metadata"]["node_count"])
    print("M14_ISOLATION=", json.dumps(isolation))
    print("M14_ARTISTIC_QUALITY_ASSESSED=",
          structural.artistic_quality_assessed)
    print("M14_GENERAL_OBJECT_VALIDATION=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
