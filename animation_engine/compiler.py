from .models import (
    AnimationIntent, AnimationOperation, AnimationPlan,
    AnimationPresetName, AnimationSpecification, AnimationTarget,
    IdleMotionDefinition, OrbitDefinition, TurntableDefinition,
)
from .validation import validate_animation_specification


def build_animation_specification(
    blueprint, *, preset, plan_id, job_id, revision_id,
    duration_seconds=5.0, fps=24, resolution=(512, 512),
    camera_name="GenerationCamera",
):
    kind = AnimationPresetName(preset)
    targets = tuple(AnimationTarget(
        node.generated_object_names[0], node.component_id, node.semantic_role
    ) for node in blueprint.component_graph.nodes)
    names = tuple(target.object_name for target in targets)
    intent = AnimationIntent(
        kind, blueprint.domain.value, float(duration_seconds), int(fps),
        tuple(resolution),
    )
    turntable = orbit = idle = None
    if kind is AnimationPresetName.TURNTABLE_360:
        turntable = TurntableDefinition(names, (0, 0, 0), False)
    elif kind in {AnimationPresetName.CAMERA_ORBIT,
                  AnimationPresetName.PRODUCT_REVEAL}:
        orbit = OrbitDefinition(
            camera_name, names, -55 if kind is AnimationPresetName.PRODUCT_REVEAL else 0,
            35 if kind is AnimationPresetName.PRODUCT_REVEAL else 360,
            24, None, "ease_in_out",
        )
    else:
        # Discover idle-motion targets from anatomy tags (validation_rules),
        # not fixed component_id literals -- works for any archetype's
        # actual object names (see anatomy_engine/layout.py tagging).
        tags_by_component = {
            node.component_id: node.validation_rules
            for node in blueprint.component_graph.nodes
        }

        def _tagged(tag):
            return tuple(
                target.object_name for target in targets
                if tag in tags_by_component.get(target.component_id, ())
            )

        idle = IdleMotionDefinition(
            _tagged("idle_torso"), _tagged("idle_head"), _tagged("idle_tail"),
            .035, 3.0, 7.0, 2.0,
        )
    spec = AnimationSpecification(
        f"animation-{plan_id}", plan_id, job_id, revision_id, intent,
        targets, camera_name, turntable, orbit, idle,
    )
    result = validate_animation_specification(spec)
    if not result.valid:
        raise ValueError("; ".join(result.errors))
    return spec


def compile_animation_plan(spec):
    frames = round(spec.intent.duration_seconds*spec.intent.fps)
    common = dict(
        plan_id=spec.plan_id, job_id=spec.job_id,
        revision_id=spec.revision_id, frame_start=1, frame_end=frames+1,
        fps=spec.intent.fps,
    )
    preset = spec.intent.preset
    if preset is AnimationPresetName.TURNTABLE_360:
        tool = "create_turntable_animation"
        arguments = {**common,
            "object_names": list(spec.turntable.subject_names),
            "pivot": list(spec.turntable.pivot), "clockwise": spec.turntable.clockwise,
            "angle_degrees": 360.0, "interpolation": "linear"}
    elif preset in {AnimationPresetName.CAMERA_ORBIT,
                    AnimationPresetName.PRODUCT_REVEAL}:
        tool = ("create_product_reveal_animation"
                if preset is AnimationPresetName.PRODUCT_REVEAL
                else "create_camera_orbit_animation")
        arguments = {**common, "camera_name": spec.camera_name,
            "object_names": list(spec.orbit.subject_names),
            "azimuth_start": spec.orbit.azimuth_start,
            "azimuth_end": spec.orbit.azimuth_end,
            "elevation": spec.orbit.elevation, "radius": spec.orbit.radius,
            "interpolation": spec.orbit.interpolation}
    else:
        tool = "create_creature_idle_animation"
        arguments = {**common,
            "torso_names": list(spec.idle.torso_names),
            "head_names": list(spec.idle.head_names),
            "tail_names": list(spec.idle.tail_names),
            "vertical_amplitude": spec.idle.vertical_amplitude,
            "head_degrees": spec.idle.head_degrees,
            "tail_degrees": spec.idle.tail_degrees,
            "jaw_degrees": spec.idle.jaw_degrees,
            "interpolation": "ease_in_out"}
    render = AnimationOperation("anim_002", "render_video", {
        "output_name": spec.specification_id, "container": "MP4",
        "width": spec.intent.resolution[0], "height": spec.intent.resolution[1],
        "quality": "medium", "overwrite": True,
    })
    return AnimationPlan(
        spec.plan_id, preset, 1, frames+1, spec.intent.fps,
        (AnimationOperation("anim_001", tool, arguments), render),
    )
