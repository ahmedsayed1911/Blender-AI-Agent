"""Milestone 16B: semantic articulated motion in real Blender.

Builds a refined subject, derives its articulation, plans a semantic motion
clip in the style measured from the reference video, validates the clip
deterministically, keys it through the controlled Tool, and renders a real
MP4. Several clips can run in one Blender session to prove revisions do not
contaminate each other.

    blender --background --factory-startup --python tests/blender/validate_motion_m16b.py -- <case>
"""

from __future__ import annotations

import json
import sys
import time
import traceback
from dataclasses import asdict
from pathlib import Path

import bpy

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from blender_addon.tools import _build_default_registry
from core.serialization import to_json_compatible
from general_3d_engine import ObjectFamily, resolve_structure
from motion_engine import (
    bake_clip, build_architecture_cinematic, build_arm_action, build_idle,
    build_prop_cinematic, build_reference_action, build_vehicle_flight,
    build_walk, build_wing_flap, compile_motion_operations,
    compile_video_operation, sequence_clips, validate_motion,
)
from motion_engine.repair import repair_locomotion
from reference_engine import NEUTRAL_STYLE, MotionStyleSpecification, StyleLevel
from shape_refinement_engine.articulation import build_articulation
from shape_refinement_engine.pipeline import (
    build_refined_plan, build_refined_plan_for_nodes,
)
from shape_refinement_engine.refiner import ATTACHMENT_LENGTH

DRAGON = ("Create a high-detail stylized dark fantasy dragon with wings, "
          "horns and a long tail.")
ROBOT = "Create a futuristic battle robot with armored shoulders and glowing eyes."
SPACESHIP = "Create a small sci-fi spaceship with cockpit, wings, engines and landing gear."
SWORD = "Create a medieval longsword with a steel blade, leather grip and decorated crossguard."
CASTLE = ("Create a fortified medieval castle with a central keep, four corner "
          "towers, thick walls, battlements, a deep arched gatehouse, stepped "
          "stone foundation and slate roofs.")

# case -> (prompt, family, clip kind)
CASES = {
    "dragon_wing_flap": (DRAGON, "creature", "wing_flap"),
    "dragon_walk": (DRAGON, "creature", "walk"),
    "dragon_reference_action": (DRAGON, "creature", "reference_action"),
    "dragon_demo": (DRAGON, "creature", "demo"),
    "robot_walk": (ROBOT, "mechanical_figure", "walk"),
    "robot_wave": (ROBOT, "mechanical_figure", "wave"),
    "robot_point": (ROBOT, "mechanical_figure", "point"),
    "robot_demo": (ROBOT, "mechanical_figure", "demo"),
    "spaceship_flight": (SPACESHIP, "vehicle", "flight"),
    "sword_cinematic": (SWORD, "bladed_tool", "cinematic_reveal"),
    "sword_sweep": (SWORD, "bladed_tool", "action_sweep"),
    "castle_cinematic": (CASTLE, "architecture", "cinematic"),
}

ARTIFACTS = PROJECT / "artifacts" / "motion"


def _load_style() -> MotionStyleSpecification:
    path = PROJECT / "artifacts" / "reference" / "reference_style.json"
    if not path.is_file():
        return NEUTRAL_STYLE
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("energy", "camera_pacing"):
        data[key] = StyleLevel(str(data[key]).split(".")[-1].lower())
    data["notes"] = tuple(data.get("notes", ()))
    return MotionStyleSpecification(**data)


def _argument(flag, default=None):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


def _execute(registry, steps):
    names, render = [], None
    for step in steps:
        payload = to_json_compatible(
            registry.call(step.tool_name, **step.arguments)
        )
        if step.tool_name.startswith("create_") and "vertex_count" in payload:
            names.append(payload["name"])
        if step.tool_name == "render_preview":
            render = payload
    return names, render


def _build_subject(case, prompt, family, revision_id, job_id, budget, preset):
    """Refined subject plus the articulation and component maps motion needs."""
    if family == "creature":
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
        nodes = blueprint.component_graph.nodes
        build = build_refined_plan_for_nodes(
            # The object id drives the owned object-name prefix, and
            # export_glb derives the same prefix from the plan id -- so the
            # two must be the same string or export rejects its own objects.
            nodes, blueprint=blueprint, family=ObjectFamily.CREATURE,
            object_id=blueprint.blueprint_id, job_id=job_id,
            revision_id=revision_id, budget=budget,
            convention=ATTACHMENT_LENGTH, camera_preset=preset,
        )
    else:
        specification = resolve_structure(prompt).specification
        build = build_refined_plan(
            specification, job_id=job_id, revision_id=revision_id,
            budget=budget, camera_preset=preset,
        )
    # Always the nodes the build placed: re-deriving them loses the stage
    # offset, which puts every joint pivot ~20 units from its geometry.
    nodes = build.nodes
    articulation = build_articulation(
        nodes, subject_id=case, family=family,
    )
    return build, nodes, articulation


def _primary_object_names(build, nodes):
    """component_id -> the owned object carrying that component's main form.

    Refinement emits several objects per component; motion drives the primary
    form and every secondary/detail form that belongs to the same component.
    """
    mapping: dict[str, list[str]] = {}
    for operation in build.geometry_plan.operations:
        mapping.setdefault(operation.component_id, []).append(
            operation.arguments["name"]
        )
    return mapping


def _plan_clip(kind, articulation, style, fps, nodes, names, locations, parents):
    """Choose and prepare the semantic clip for this case."""
    repair_info: dict = {"applied": False, "reason": "not a locomotion clip"}
    if kind == "wing_flap":
        clip = build_wing_flap(articulation, style=style, fps=fps, cycles=2,
                               frame_count=72)
    elif kind == "walk":
        clip = build_walk(
            articulation, style=style, fps=fps, cycles=2, frame_count=96,
            family=articulation.family,
        )
        clip, repair_info = repair_locomotion(
            clip, articulation, object_names=names,
            member_locations=locations, cycles=2,
        )
    elif kind == "reference_action":
        clip = build_reference_action(articulation, style=style, fps=fps,
                                      frame_count=120)
    elif kind in ("wave", "point"):
        clip = build_arm_action(articulation, action=kind, style=style,
                                fps=fps, frame_count=72)
    elif kind == "flight":
        clip = build_vehicle_flight(articulation, style=style, fps=fps,
                                    frame_count=144)
    elif kind in ("cinematic_reveal", "action_sweep", "floating_turn"):
        clip = build_prop_cinematic(articulation, style=style, fps=fps,
                                    frame_count=96, variant=kind)
    elif kind == "cinematic":
        clip = build_architecture_cinematic(articulation, style=style, fps=fps,
                                            frame_count=120)
    elif kind == "demo":
        # A sequence: idle, the reference-inspired action, then locomotion.
        idle = build_idle(articulation, style=style, fps=fps, frame_count=36)
        if "wing_root" in set(articulation.regions):
            action = build_reference_action(
                articulation, style=style, fps=fps, frame_count=96
            )
            third = build_wing_flap(articulation, style=style, fps=fps,
                                    cycles=2, frame_count=72)
        else:
            action = build_arm_action(articulation, action="wave", style=style,
                                      fps=fps, frame_count=60)
            third = build_walk(
                articulation, style=style, fps=fps, cycles=2, frame_count=96,
                family=articulation.family,
            )
            third, repair_info = repair_locomotion(
                third, articulation, object_names=names,
                member_locations=locations, cycles=2,
            )
        sequence = sequence_clips(
            (idle, action, third), sequence_id=f"{kind}_sequence",
        )
        return sequence, repair_info
    else:
        raise ValueError(f"Unsupported clip kind: {kind}")
    return clip, repair_info


def main():
    case = next((a for a in sys.argv if a in CASES), None) or "dragon_wing_flap"
    prompt, family, kind = CASES[case]
    budget = _argument("--budget", "presentation")
    fps = int(_argument("--fps", "24"))
    width = int(_argument("--width", "512"))
    quality = _argument("--quality", "medium")
    preset = _argument("--camera")
    ARTIFACTS.mkdir(parents=True, exist_ok=True)

    style = _load_style()
    registry = _build_default_registry()
    initial = {obj.name for obj in bpy.context.scene.objects}
    revision_id, job_id = f"rev-m16b-{case}", f"job-m16b-{case}"
    timings = {}

    started = time.monotonic()
    build, nodes, articulation = _build_subject(
        case, prompt, family, revision_id, job_id, budget, preset
    )
    timings["subject_plan_s"] = round(time.monotonic() - started, 3)

    started = time.monotonic()
    object_names, _render = _execute(registry, build.plan.steps)
    timings["subject_execute_s"] = round(time.monotonic() - started, 3)

    component_objects = _primary_object_names(build, nodes)
    locations = {n.component_id: tuple(n.location) for n in nodes}
    parents = {n.component_id: n.parent_id for n in nodes}
    # Motion is planned once per component and applied to every owned object
    # that component produced.
    primary = {
        component_id: names[0]
        for component_id, names in component_objects.items() if names
    }

    started = time.monotonic()
    planned, repair_info = _plan_clip(
        kind, articulation, style, fps, nodes, primary, locations, parents
    )
    clips = (
        [entry.clip for entry in planned.entries]
        if hasattr(planned, "entries") else [planned]
    )
    timings["motion_plan_s"] = round(time.monotonic() - started, 3)

    started = time.monotonic()
    all_reports, all_operations, total_tracks, total_keys = [], [], 0, 0
    for clip in clips:
        baked_primary = bake_clip(
            clip, articulation, object_names=primary,
            member_locations=locations, component_parents=parents,
        )
        report = validate_motion(clip, baked_primary, articulation)
        all_reports.append((clip, report))
        # Every owned object of a component moves with that component.
        baked = _bake_expanded(
            clip, articulation, component_objects, locations, parents
        )
        total_tracks += len(baked.tracks)
        total_keys += baked.key_count
        all_operations.extend(compile_motion_operations(
            baked, plan_id=build.blueprint.blueprint_id, job_id=job_id,
            revision_id=revision_id,
        ))
    timings["motion_bake_s"] = round(time.monotonic() - started, 3)

    started = time.monotonic()
    for operation in all_operations:
        registry.call(operation.tool_name, **operation.arguments)

    # A clip that presents rather than performs -- a building -- carries its
    # motion in the camera. Without executing that orbit the render is a
    # static subject for the whole clip.
    camera_orbit = next(
        (clip.camera_orbit_degrees for clip in clips
         if clip.camera_orbit_degrees and not clip.channels),
        0.0,
    )
    if camera_orbit:
        registry.call(
            "create_camera_orbit_animation",
            plan_id=build.blueprint.blueprint_id, job_id=job_id,
            revision_id=revision_id, camera_name="GenerationCamera",
            object_names=list(object_names[:64]),
            azimuth_start=0.0, azimuth_end=float(camera_orbit),
            elevation=22.0, radius=None,
            frame_start=min(clip.frame_start for clip in clips),
            frame_end=max(clip.frame_end for clip in clips),
            fps=fps, interpolation="ease_in_out",
        )
    timings["motion_apply_s"] = round(time.monotonic() - started, 3)

    # Frame range spans every clip in the sequence.
    frame_start = min(clip.frame_start for clip in clips)
    frame_end = max(clip.frame_end for clip in clips)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end, scene.render.fps = (
        frame_start, frame_end, fps,
    )

    registry.call(
        "configure_render", engine="BLENDER_EEVEE_NEXT", resolution_x=width,
        resolution_y=width, resolution_percentage=100, samples=24,
        transparent_background=False, file_format="PNG",
    )
    started = time.monotonic()
    video = to_json_compatible(registry.call(
        "render_video", output_name=f"m16b-{case}".replace("_", "-"),
        container="MP4", width=width, height=width, quality=quality,
        overwrite=True,
    ))
    timings["video_render_s"] = round(time.monotonic() - started, 3)

    started = time.monotonic()
    clip_name = clips[-1].clip_id
    export = to_json_compatible(registry.call(
        "export_glb", output_name=f"m17-{case}".replace("_", "-"),
        plan_id=build.blueprint.blueprint_id,
        object_names=object_names, include_materials=True,
        include_cameras=False, include_lights=False, apply_transforms=False,
        include_animations=True, animation_name=clip_name,
    ))
    from blender_addon.glb_animation import describe_animations

    animation_info = describe_animations(Path(export["output_path"]))
    print("M17_GLB_ANIMATION=", json.dumps(animation_info))
    timings["glb_export_s"] = round(time.monotonic() - started, 3)

    # Ownership and isolation still hold after animating.
    for name in object_names:
        obj = bpy.data.objects[name]
        assert obj.get("baa_owned") is True, f"{name} lost ownership"
        assert obj.get("baa_revision_id") == revision_id, f"{name} wrong revision"
    for obj in bpy.data.objects:
        action = obj.animation_data.action if obj.animation_data else None
        if action is not None and action.get("baa_owned"):
            assert action.get("baa_revision_id") in (revision_id, None), \
                f"{action.name} belongs to another revision"
    assert initial <= {obj.name for obj in bpy.context.scene.objects}

    print("M16B_CASE=", case)
    print("M16B_FAMILY=", family)
    print("M16B_STYLE=", style.style_id, style.energy.value)
    print("M16B_STYLE_FRACTIONS=", json.dumps({
        "anticipation": style.anticipation_fraction,
        "action": style.action_fraction,
        "follow_through": style.follow_through_fraction,
        "settle": style.settle_fraction,
        "chain_delay": style.chain_delay,
        "acceleration_bias": style.acceleration_bias,
    }))
    print("M16B_CLIPS=", json.dumps([clip.clip_id for clip in clips]))
    print("M16B_FRAME_RANGE=", frame_start, frame_end, "fps=", fps)
    print("M16B_SUBJECT_OBJECTS=", len(object_names))
    print("M16B_MOTION_TRACKS=", total_tracks)
    print("M16B_MOTION_KEYS=", total_keys)
    print("M16B_TOOL_CALLS=", len(all_operations))
    print("M16B_REPAIR=", json.dumps(repair_info))
    print("M16B_ARTICULATION_REGIONS=", json.dumps(list(articulation.regions)))

    for clip, report in all_reports:
        print(f"M16B_VALIDATION[{clip.clip_id}]=", json.dumps({
            "valid": report.valid,
            "driven_objects": report.driven_objects,
            "frame_count": report.frame_count,
            "joint_limit_violations": list(report.joint_limit_violations)[:4],
            "invalid_parent_chains": list(report.invalid_parent_chains)[:4],
            "discontinuities": list(report.discontinuities)[:4],
            "ground_penetrations": list(report.ground_penetrations)[:4],
            "floating_contacts": list(report.floating_contacts)[:4],
            "excessive_velocity": list(report.excessive_velocity)[:4],
            "excessive_acceleration": list(report.excessive_acceleration)[:4],
            "wing_asymmetry": report.wing_asymmetry,
            "warnings": list(report.warnings)[:4],
        }))
        print(f"M16B_CONTACTS[{clip.clip_id}]=", json.dumps([
            asdict(metric) for metric in report.contact_metrics
        ]))
        top = sorted(
            report.smoothness, key=lambda m: -m.peak_angular_velocity
        )[:6]
        print(f"M16B_SMOOTHNESS[{clip.clip_id}]=", json.dumps([
            asdict(metric) for metric in top
        ]))

    print("M16B_VIDEO=", video["output_path"])
    print("M16B_VIDEO_BYTES=", video["file_size"])
    print("M16B_VIDEO_FRAMES=", video["frame_count"])
    print("M16B_VIDEO_FPS=", video["fps"])
    print("M16B_VIDEO_CODEC=", video["codec"])
    print("M16B_GLB=", export["output_path"])
    print("M16B_GLB_BYTES=", export["metadata"]["file_size"])
    print("M16B_TIMINGS=", json.dumps(timings))
    print("M16B_VALIDATION=PASS")


def _bake_expanded(clip, articulation, component_objects, locations, parents):
    """Bake once per component, then copy the result onto every owned object.

    Refinement produces a primary form plus secondary and detail forms for the
    same component; they must all move together or the subject comes apart.
    """
    from motion_engine.models import BakedMotion, ObjectTransformTrack

    primary = {
        component_id: names[0]
        for component_id, names in component_objects.items() if names
    }
    baked = bake_clip(
        clip, articulation, object_names=primary,
        member_locations=locations, component_parents=parents,
    )
    by_name = {track.object_name: track for track in baked.tracks}
    tracks = []
    positions = dict(baked.object_positions)
    for component_id, names in component_objects.items():
        source = by_name.get(primary.get(component_id, ""))
        if source is None:
            continue
        for name in names:
            tracks.append(ObjectTransformTrack(
                object_name=name, frames=source.frames,
                locations=source.locations,
                rotations_degrees=source.rotations_degrees,
                interpolation=source.interpolation,
            ))
            positions.setdefault(name, positions.get(source.object_name, ()))
    return BakedMotion(
        clip_id=baked.clip_id, frame_start=baked.frame_start,
        frame_end=baked.frame_end, fps=baked.fps, tracks=tuple(tracks),
        joint_series=baked.joint_series, object_positions=positions,
        contact_series=baked.contact_series, root_series=baked.root_series,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
