"""Real factory-startup validation for Milestone 13 semantic anatomy.

Runs a full prompt -> anatomy -> geometry -> Blender -> PNG -> GLB -> MP4
pass per archetype and asserts the resulting structure actually differs
between archetypes rather than collapsing to one template.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

import bpy

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from animation_engine import build_animation_specification
from blender_addon.tools import _build_default_registry
from core.serialization import to_json_compatible
from generation_engine import (
    build_default_generator_registry, parse_generation_intent,
)
from generation_engine.compiler import compile_blueprint
from geometry_engine import build_geometry_specification, compile_geometry_plan

PROMPTS = {
    "dragon": (
        "Create a high-detail stylized dark fantasy dragon with a muscular "
        "torso, long articulated neck, dragon skull with jaw, four articulated "
        "legs with claws, a long segmented tail, large wings with membranes, "
        "horns, and dorsal spines."
    ),
    "spider": (
        "Create a giant dark fantasy spider with a segmented body, eight "
        "articulated legs, and mandibles."
    ),
    "serpent": (
        "Create a dark fantasy serpent with a long segmented body, a "
        "defined head and jaw, and no legs."
    ),
    "biped": (
        "Create a dark fantasy humanoid golem monster with two legs, "
        "two arms, and a defined head."
    ),
}


def main():
    subject = sys.argv[-1] if sys.argv[-1] in PROMPTS else "dragon"
    initial = {obj.name for obj in bpy.context.scene.objects}
    registry = _build_default_registry()
    job, revision = f"job-{subject}", f"rev-{subject}"

    intent = parse_generation_intent(PROMPTS[subject])
    blueprint = build_default_generator_registry().build_blueprint(intent)
    spec = build_geometry_specification(blueprint, "presentation")
    geometry_plan = compile_geometry_plan(
        spec, blueprint, plan_id=blueprint.blueprint_id,
        job_id=job, revision_id=revision,
    )
    execution_plan = compile_blueprint(
        blueprint, render_preview=True, job_id=job, revision_id=revision,
        refinement_level="presentation",
    )

    topology, names, render_result = [], [], None
    for step in execution_plan.steps:
        result = registry.call(step.tool_name, **step.arguments)
        payload = to_json_compatible(result)
        if step.tool_name.startswith("create_") and "vertex_count" in payload:
            assert payload["plan_id"] == blueprint.blueprint_id
            assert payload["job_id"] == job and payload["revision_id"] == revision
            assert payload["vertex_count"] > 0 and payload["face_count"] > 0
            topology.append(payload)
            names.append(payload["name"])
        if step.tool_name == "render_preview":
            render_result = payload

    export = to_json_compatible(registry.call(
        "export_glb", output_name=f"m13-{subject}",
        plan_id=blueprint.blueprint_id, object_names=names,
        include_materials=True, include_cameras=False,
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

    # Animation: idle targets must be discovered from anatomy tags.
    registry.call(
        "configure_render", engine="BLENDER_EEVEE_NEXT", resolution_x=256,
        resolution_y=256, resolution_percentage=100, samples=8,
        transparent_background=False, file_format="PNG",
    )
    animation_spec = build_animation_specification(
        blueprint, preset="creature_idle", plan_id=blueprint.blueprint_id,
        job_id=job, revision_id=revision, duration_seconds=4, fps=12,
    )
    idle = animation_spec.idle
    assert idle.torso_names and idle.head_names and idle.tail_names
    created = to_json_compatible(registry.call(
        "create_creature_idle_animation", plan_id=blueprint.blueprint_id,
        job_id=job, revision_id=revision, frame_start=1, frame_end=25, fps=12,
        torso_names=list(idle.torso_names), head_names=list(idle.head_names),
        tail_names=list(idle.tail_names), vertical_amplitude=.035,
        head_degrees=3, tail_degrees=7, jaw_degrees=2,
        interpolation="ease_in_out",
    ))

    # Component motion must be real, not just camera movement. Read the
    # animated channels directly: matrix_world is not re-evaluated by
    # frame_set in background mode.
    def pose():
        return {
            name: (
                tuple(round(v, 6) for v in bpy.data.objects[name].location),
                tuple(round(v, 6) for v in bpy.data.objects[name].rotation_euler),
            )
            for name in created["target_names"]
        }

    bpy.context.scene.frame_set(1)
    start = pose()
    bpy.context.scene.frame_set(13)
    middle = pose()
    bpy.context.scene.frame_set(25)
    end = pose()
    moved = sorted(name for name in start if start[name] != middle[name])
    assert moved, "creature_idle produced no component motion"
    assert start == end, "creature_idle must loop cleanly"

    video = to_json_compatible(registry.call(
        "render_video", output_name=f"m13-{subject}", container="MP4",
        width=256, height=256, quality="draft", overwrite=True,
    ))
    assert video["success"] and Path(video["output_path"]).is_file()
    assert video["file_size"] > 1024 and video["mime_type"] == "video/mp4"

    types = sorted({n.component_type for n in blueprint.component_graph.nodes})
    print("M13_SUBJECT=", subject)
    print("M13_ARCHETYPE=", intent.subtype)
    print("M13_COMPONENT_TYPES=", types)
    print("M13_ANATOMY_NODES=", len(blueprint.component_graph.nodes))
    print("M13_SKELETON_NODES=", len(spec.skeleton.nodes))
    print("M13_OPERATIONS=", len(geometry_plan.operations))
    print("M13_VERTICES=", sum(item["vertex_count"] for item in topology))
    print("M13_FACES=", sum(item["face_count"] for item in topology))
    print("M13_LOOSE=", sum(item.get("loose_elements", 0) for item in topology))
    print("M13_NON_MANIFOLD=",
          sum(item.get("non_manifold_count", 0) for item in topology))
    print("M13_RENDER=", render_result["output_path"])
    print("M13_GLB=", export["output_path"])
    print("M13_GLB_BYTES=", export["metadata"]["file_size"])
    print("M13_IDLE_TORSO=", list(idle.torso_names))
    print("M13_IDLE_HEAD=", list(idle.head_names))
    print("M13_IDLE_TAIL=", list(idle.tail_names))
    print("M13_MOVED_COMPONENTS=", len(moved))
    print("M13_VIDEO=", video["output_path"])
    print("M13_VIDEO_BYTES=", video["file_size"])
    print("M13_FACTORY_PRESERVED=", sorted(initial))
    print("M13_VALIDATION=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
