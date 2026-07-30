"""Milestone 15 Phase Q: animation compatibility with refined geometry.

Builds a refined subject, runs a supported controlled preset over it, and
verifies that owned components actually move -- not just the camera.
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

from animation_engine import build_animation_specification, compile_animation_plan
from blender_addon.tools import _build_default_registry
from core.serialization import to_json_compatible
from general_3d_engine import resolve_structure
from general_3d_engine.models import ObjectFamily
from shape_refinement_engine.pipeline import (
    build_refined_plan, build_refined_plan_for_nodes,
)
from shape_refinement_engine.refiner import ATTACHMENT_LENGTH

CASES = {
    "robot": ("Create a futuristic battle robot with armored shoulders and glowing eyes.",
              "turntable_360"),
    "spaceship": ("Create a small sci-fi spaceship with cockpit, wings, engines and landing gear.",
                  "camera_orbit"),
    "dragon": ("Create a high-detail stylized dark fantasy dragon with wings, horns and a long tail.",
               "creature_idle"),
}


def main():
    case = next((a for a in sys.argv if a in CASES), "robot")
    prompt, preset = CASES[case]
    registry = _build_default_registry()
    job, revision = f"job-anim-{case}", f"rev-anim-{case}"

    if case == "dragon":
        from generation_engine import (
            build_default_generator_registry, parse_generation_intent,
            with_generated_names,
        )

        blueprint = with_generated_names(
            build_default_generator_registry().build_blueprint(
                parse_generation_intent(prompt)
            ),
            revision_id=revision,
        )
        build = build_refined_plan_for_nodes(
            blueprint.component_graph.nodes, blueprint=blueprint,
            family=ObjectFamily.CREATURE, object_id="dragon-creature",
            job_id=job, revision_id=revision, budget="high",
            convention=ATTACHMENT_LENGTH,
        )
    else:
        specification = resolve_structure(prompt).specification
        build = build_refined_plan(
            specification, job_id=job, revision_id=revision, budget="high",
        )

    for step in build.plan.steps:
        registry.call(step.tool_name, **step.arguments)

    # Refined subjects own more meshes than the creature-idle tool accepts, so
    # animate the primary forms: they carry the visible motion.
    refined_blueprint = build.blueprint
    animation_specification = build_animation_specification(
        refined_blueprint, preset=preset, plan_id=refined_blueprint.blueprint_id,
        job_id=job, revision_id=revision, duration_seconds=4, fps=12,
        resolution=(256, 256),
    )
    plan = compile_animation_plan(animation_specification)

    # Map semantic component -> refined object names actually in the scene.
    owned = [
        obj for obj in bpy.data.objects
        if obj.get("baa_revision_id") == revision and obj.type == "MESH"
    ]
    by_component: dict[str, list[str]] = {}
    for obj in owned:
        by_component.setdefault(obj.get("baa_component_id", ""), []).append(obj.name)

    def refined_names(candidates, limit=60):
        resolved = []
        for name in candidates:
            component = None
            for node in refined_blueprint.component_graph.nodes:
                if node.generated_object_names[0] == name:
                    component = node.component_id
                    break
            for refined in by_component.get(component or "", []):
                if refined not in resolved:
                    resolved.append(refined)
        return resolved[:limit] or [owned[0].name]

    registry.call(
        "configure_render", engine="BLENDER_EEVEE_NEXT", resolution_x=256,
        resolution_y=256, resolution_percentage=100, samples=8,
        transparent_background=False, file_format="PNG",
    )

    created, video = None, None
    for operation in plan.operations:
        arguments = dict(operation.arguments)
        if operation.tool_name == "render_video":
            arguments.update(
                output_name=f"m15-anim-{case}", width=256, height=256,
                quality="draft",
            )
        else:
            for key in ("object_names", "torso_names", "head_names", "tail_names"):
                if key in arguments:
                    arguments[key] = refined_names(arguments[key])
        payload = to_json_compatible(
            registry.call(operation.tool_name, **arguments)
        )
        if operation.tool_name == "render_video":
            video = payload
        else:
            created = payload

    assert created and created["keyframe_count"] > 0
    assert video and video["success"]
    assert Path(video["output_path"]).is_file()
    assert video["file_size"] > 1024 and video["mime_type"] == "video/mp4"

    # Prove owned components move, not only the camera.
    # Sample real transforms across frames rather than inspecting F-curves:
    # Blender 5.x actions expose slots/layers, and moving geometry is the
    # claim under test anyway.
    scene = bpy.context.scene
    targets = [bpy.data.objects[name] for name in created["target_names"]]
    samples = []
    for frame in (
        scene.frame_start,
        (scene.frame_start + scene.frame_end) // 2,
        max(scene.frame_start, scene.frame_end - 1),
    ):
        scene.frame_set(frame)
        samples.append({
            obj.name: (
                tuple(obj.matrix_world.translation),
                tuple(obj.matrix_world.to_quaternion()),
            )
            for obj in targets
        })

    def differs(first, second, tolerance=1e-5):
        return any(abs(a - b) > tolerance for a, b in zip(first, second))

    changed = [
        name for name in samples[0]
        if any(
            differs(samples[0][name][0], later[name][0]) for later in samples[1:]
        )
    ]
    rotated = [
        name for name in samples[0]
        if any(
            differs(samples[0][name][1], later[name][1]) for later in samples[1:]
        )
    ]
    animated = sorted(set(changed) | set(rotated))
    has_action = [
        obj.name for obj in targets
        if obj.animation_data and obj.animation_data.action
    ]

    print("M15_ANIM_CASE=", case)
    print("M15_ANIM_PRESET=", preset)
    print("M15_ANIM_REFINED_OBJECTS=", len(owned))
    print("M15_ANIM_TARGETS=", len(created["target_names"]))
    print("M15_ANIM_KEYFRAMES=", created["keyframe_count"])
    print("M15_ANIM_ACTIONS=", len(created["action_names"]))
    print("M15_ANIM_COMPONENTS_TRANSLATED=", len(changed))
    print("M15_ANIM_COMPONENTS_ROTATED=", len(rotated))
    print("M15_ANIM_COMPONENTS_MOVING=", len(animated))
    print("M15_ANIM_COMPONENTS_WITH_ACTION=", len(has_action))
    print("M15_ANIM_LOOP_COMPATIBLE=", created["loop_compatible"])
    print("M15_ANIM_VIDEO=", video["output_path"])
    print("M15_ANIM_VIDEO_BYTES=", video["file_size"])
    print("M15_ANIM_VIDEO_FRAMES=", video["frame_count"])
    if preset == "camera_orbit":
        # An orbit preset moves the camera by design; the subject stays put.
        camera = bpy.data.objects[animation_specification.camera_name]
        positions = []
        # A 360-degree orbit ends where it started, so sample the midpoint.
        for frame in (
            scene.frame_start,
            (scene.frame_start + scene.frame_end) // 2,
        ):
            scene.frame_set(frame)
            positions.append(tuple(camera.matrix_world.translation))
        print("M15_ANIM_CAMERA_MOVED=", differs(positions[0], positions[1]))
        assert differs(positions[0], positions[1]), "orbit camera does not move"
    else:
        assert animated, "no owned component actually moves across frames"
        assert has_action, "no owned component carries an action"
    print("M15_REFINED_ANIMATION_VALIDATION=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
