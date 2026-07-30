"""Real factory-startup validation for Milestone 11 controlled geometry."""

from __future__ import annotations

import sys
import traceback
from dataclasses import asdict
from pathlib import Path

import bpy

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from blender_addon.tools import _build_default_registry
from core.serialization import to_json_compatible
from generation_engine import build_default_generator_registry, parse_generation_intent
from generation_engine.compiler import compile_blueprint
from geometry_engine import build_geometry_specification, compile_geometry_plan

SUBJECTS = {
    "lamp": (
        "Create a refined modern adjustable desk lamp with a weighted circular "
        "base, connected articulated arms, visible pivot housings, a rounded "
        "open lamp shade, bulb housing, and a visible cable."
    ),
    "creature": (
        "Create a refined stylized dark-fantasy quadruped creature with a heavy "
        "connected torso, curved neck, defined head and jaw, four segmented "
        "grounded legs, a tapered curved tail, paired horns, glowing eyes, and "
        "a readable dorsal-spine silhouette."
    ),
}


def main():
    subject = sys.argv[-1] if sys.argv[-1] in SUBJECTS else "lamp"
    initial = {obj.name for obj in bpy.context.scene.objects}
    registry = _build_default_registry()
    blueprint = build_default_generator_registry().build_blueprint(
        parse_generation_intent(SUBJECTS[subject])
    )
    spec = build_geometry_specification(blueprint, "presentation")
    geometry_plan = compile_geometry_plan(
        spec, blueprint, plan_id=blueprint.blueprint_id,
        job_id=f"job-{subject}", revision_id=f"rev-{subject}",
    )
    execution_plan = compile_blueprint(
        blueprint, render_preview=True, job_id=f"job-{subject}",
        revision_id=f"rev-{subject}", refinement_level="presentation",
    )
    topology, names, render_result = [], [], None
    for step in execution_plan.steps:
        result = registry.call(step.tool_name, **step.arguments)
        payload = to_json_compatible(result)
        if step.tool_name.startswith("create_") and "vertex_count" in payload:
            assert payload["plan_id"] == blueprint.blueprint_id
            assert payload["job_id"] == f"job-{subject}"
            assert payload["revision_id"] == f"rev-{subject}"
            assert payload["vertex_count"] > 0 and payload["face_count"] > 0
            topology.append(payload)
            names.append(payload["name"])
        if step.tool_name == "render_preview":
            render_result = payload
    export = to_json_compatible(registry.call("export_glb",
        output_name=f"m11-{subject}", plan_id=blueprint.blueprint_id,
        object_names=names, include_materials=True, include_cameras=False,
        include_lights=False, apply_transforms=True,
    ))
    for node in blueprint.component_graph.nodes:
        obj = bpy.data.objects[node.generated_object_names[0]]
        assert obj.get("baa_owned") is True
        assert obj.get("baa_component_id") == node.component_id
        assert obj.type == "MESH" and not obj.hide_render
    assert initial <= {obj.name for obj in bpy.context.scene.objects}
    assert render_result and render_result["success"]
    assert Path(render_result["output_path"]).is_file()
    assert Path(export["output_path"]).is_file()
    print("M11_SUBJECT=", subject)
    print("M11_SKELETON_NODES=", len(spec.skeleton.nodes))
    print("M11_SKELETON_EDGES=", len(spec.skeleton.edges))
    print("M11_OPERATIONS=", len(geometry_plan.operations))
    print("M11_OBJECTS=", names)
    print("M11_VERTICES=", sum(item["vertex_count"] for item in topology))
    print("M11_FACES=", sum(item["face_count"] for item in topology))
    print("M11_RENDER=", render_result["output_path"])
    print("M11_RENDER_BYTES=", render_result["file_size"])
    print("M11_GLB=", export["output_path"])
    print("M11_GLB_BYTES=", export["metadata"]["file_size"])
    print("M11_FACTORY_OBJECTS_PRESERVED=", sorted(initial))
    print("M11_VALIDATION=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
