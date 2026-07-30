"""Milestone 16B: semantic articulated motion."""

import math

import pytest

from general_3d_engine import (
    ObjectFamily, compile_to_component_nodes, resolve_structure,
)
from generation_engine import (
    build_default_generator_registry, parse_generation_intent,
    with_generated_names,
)
from motion_engine import (
    MAX_CLIP_FRAMES, ChainMotion, ChannelKind, ContactEvent, Interpolation,
    JointHierarchy, MotionChannel, MotionClipSpecification, MotionKey,
    RootMotion, RootMotionKind, bake_clip, build_arm_action, build_idle,
    build_prop_cinematic, build_reference_action, build_vehicle_flight,
    build_walk, build_wing_flap, compile_motion_operations,
    measure_smoothness, sequence_clips, validate_motion,
)
from motion_engine.easing import apply_bias, damped_settle, ease
from motion_engine.kinematics import (
    decompose, euler_to_matrix, matrix_to_euler, multiply, rotation_about,
    transform_point,
)
from motion_engine.repair import balance_limb_stride, repair_locomotion
from motion_engine.sampler import _chain_pose
from reference_engine import NEUTRAL_STYLE
from reference_engine.models import MotionStyleSpecification, StyleLevel
from shape_refinement_engine.articulation import build_articulation

DRAGON = "Create a high-detail stylized dark fantasy dragon with wings and a long tail."
ROBOT = "Create a futuristic battle robot with armored shoulders and glowing eyes."
SPACESHIP = "Create a small sci-fi spaceship with cockpit, wings, engines and landing gear."
SWORD = "Create a medieval longsword with a steel blade and leather grip."


def _creature():
    blueprint = with_generated_names(
        build_default_generator_registry().build_blueprint(
            parse_generation_intent(DRAGON)
        ),
        revision_id="rev_motion",
    )
    nodes = blueprint.component_graph.nodes
    return (
        build_articulation(nodes, subject_id="dragon", family="creature"),
        {n.component_id: n.generated_object_names[0] for n in nodes},
        {n.component_id: tuple(n.location) for n in nodes},
        {n.component_id: n.parent_id for n in nodes},
    )


def _general(prompt, family, subject):
    nodes = compile_to_component_nodes(resolve_structure(prompt).specification)
    return (
        build_articulation(nodes, subject_id=subject, family=family.value),
        {n.component_id: f"Obj_{n.component_id}" for n in nodes},
        {n.component_id: tuple(n.location) for n in nodes},
        {n.component_id: n.parent_id for n in nodes},
    )


# --- interpolation ----------------------------------------------------------

@pytest.mark.parametrize("policy", list(Interpolation))
def test_every_policy_spans_zero_to_one(policy):
    assert ease(policy, 0.0) == pytest.approx(0.0, abs=1e-6)
    assert ease(policy, 1.0) == pytest.approx(1.0, abs=1e-6)
    for step in range(11):
        value = ease(policy, step / 10)
        assert -0.4 <= value <= 1.4, policy


def test_eased_policies_are_not_linear():
    """A linear ramp is what makes procedural motion read as robotic."""
    for policy in (Interpolation.EASE_IN, Interpolation.EASE_OUT,
                   Interpolation.EASE_IN_OUT, Interpolation.SMOOTHSTEP,
                   Interpolation.SMOOTHERSTEP):
        assert abs(ease(policy, .5) - .5) > 1e-9 or policy in (
            Interpolation.EASE_IN_OUT, Interpolation.SMOOTHSTEP,
            Interpolation.SMOOTHERSTEP,
        )
        # Midpoint slope differs from the linear one somewhere on the curve.
        samples = [ease(policy, t / 20) for t in range(21)]
        deltas = [b - a for a, b in zip(samples, samples[1:])]
        assert max(deltas) - min(deltas) > .01, policy


def test_bias_shifts_energy_within_a_phase():
    assert apply_bias(.5, .8) > .5      # back-loaded: accelerates into the peak
    assert apply_bias(.5, .2) < .5      # front-loaded
    assert apply_bias(.5, .5) == pytest.approx(.5)


def test_damped_settle_decays():
    early = abs(damped_settle(.05))
    late = abs(damped_settle(.95))
    assert late < early


# --- kinematics -------------------------------------------------------------

def test_euler_round_trips_through_its_matrix():
    for angles in ((0, 0, 0), (12, -30, 45), (-70, 20, 5)):
        recovered = matrix_to_euler(euler_to_matrix(angles))
        assert recovered == pytest.approx(angles, abs=1e-6)


def test_rotation_about_a_pivot_leaves_the_pivot_fixed():
    pivot = (20.0, -1.5, 1.3)
    matrix = rotation_about(pivot, (10.0, 25.0, -40.0))
    assert transform_point(matrix, pivot) == pytest.approx(pivot, abs=1e-9)


def test_composed_joints_accumulate_down_the_chain():
    """A knee rotation must carry the parts below the hip with it."""
    hip = rotation_about((0, 0, 1.0), (0, 20, 0))
    knee = rotation_about((0, 0, .5), (0, 30, 0))
    combined = multiply(hip, knee)
    point = (0, 0, 0.0)
    assert transform_point(combined, point) != pytest.approx(
        transform_point(knee, point), abs=1e-6
    )


def test_hierarchy_prefers_the_same_side_parent():
    articulation, *_ = _creature()
    hierarchy = JointHierarchy(articulation)
    knee = next(
        joint for joint in articulation.joints
        if joint.region == "knee" and joint.side == "front_left"
    )
    parent = hierarchy.parents[knee.joint_id]
    assert parent is not None
    assert hierarchy.joints[parent].side == "front_left"


# --- chain motion -----------------------------------------------------------

def test_chain_segments_lag_and_attenuate():
    chain = ChainMotion(
        region="tail", amplitude_degrees=20.0, frequency=1.0,
        phase_delay=.15, damping=.0, segment_count=5, influence_falloff=.8,
    )
    # Later segments carry less amplitude...
    peaks = [
        max(abs(_chain_pose(chain, index, t / 60)[2]) for t in range(61))
        for index in range(5)
    ]
    assert peaks == sorted(peaks, reverse=True)
    assert peaks[-1] < peaks[0] * .6
    # ...and they do not all peak at the same moment.
    def peak_time(index):
        return max(
            range(61), key=lambda t: _chain_pose(chain, index, t / 60)[2]
        )
    assert peak_time(0) != peak_time(3)


def test_chain_bounds_are_enforced():
    with pytest.raises(ValueError):
        ChainMotion(region="tail", segment_count=99)
    with pytest.raises(ValueError):
        ChainMotion(region="tail", amplitude_degrees=500)
    with pytest.raises(ValueError):
        ChainMotion(region="tail", phase_delay=.9)


# --- clip schema ------------------------------------------------------------

def test_a_clip_cannot_exceed_the_frame_ceiling():
    with pytest.raises(ValueError):
        MotionClipSpecification(
            clip_id="too_long", subject_family="creature", frame_start=1,
            frame_end=1 + MAX_CLIP_FRAMES + 5, fps=24,
        )


def test_channel_keys_must_be_ordered_and_bounded():
    with pytest.raises(ValueError):
        MotionChannel(
            region="hip", side="left", kind=ChannelKind.ROTATION,
            keys=(MotionKey(.5, (0, 0, 0)), MotionKey(.2, (0, 0, 0))),
        )
    with pytest.raises(ValueError):
        MotionChannel(
            region="hip", side="left", kind=ChannelKind.ROTATION,
            keys=(MotionKey(0.0, (0, 0, 400.0)),),
        )


def test_contact_intervals_must_be_valid():
    with pytest.raises(ValueError):
        ContactEvent(label="x", region="ankle", side="left",
                     start_time=.6, end_time=.4)


# --- wing flap --------------------------------------------------------------

def test_wing_flap_drives_every_wing_joint_not_one_board():
    articulation, names, locations, parents = _creature()
    clip = build_wing_flap(articulation, style=NEUTRAL_STYLE)
    regions = {channel.region for channel in clip.channels}
    assert {"wing_root", "wing_arm", "wing_tip"} <= regions

    baked = bake_clip(clip, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    report = validate_motion(clip, baked, articulation)
    assert report.valid, (report.joint_limit_violations, report.discontinuities)

    # The beat propagates outward: each joint moves less than the one inboard.
    speeds = {
        metric.joint_id: metric.peak_angular_velocity
        for metric in report.smoothness
    }
    assert speeds["wing_root_left"] > speeds["wing_arm_left"]
    assert speeds["wing_arm_left"] > speeds["wing_tip_left"]


def test_wing_flap_lags_outboard_joints():
    articulation, *_ = _creature()
    clip = build_wing_flap(articulation, style=NEUTRAL_STYLE)
    lags = {
        channel.region: channel.lag for channel in clip.channels
        if channel.region.startswith("wing")
    }
    assert lags["wing_root"] < lags["wing_arm"] < lags["wing_tip"]


def test_wings_stay_close_to_symmetric():
    articulation, names, locations, parents = _creature()
    clip = build_wing_flap(articulation, style=NEUTRAL_STYLE)
    baked = bake_clip(clip, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    report = validate_motion(clip, baked, articulation)
    # A bounded phase drift keeps the beat alive without desynchronising it.
    assert 0.0 < report.wing_asymmetry < 30.0


# --- locomotion -------------------------------------------------------------

def test_biped_walk_uses_hip_knee_and_ankle():
    articulation, names, locations, parents = _general(
        ROBOT, ObjectFamily.MECHANICAL_FIGURE, "robot"
    )
    clip = build_walk(articulation, style=NEUTRAL_STYLE,
                      family="mechanical_figure")
    regions = {channel.region for channel in clip.channels}
    assert {"hip", "knee", "ankle", "shoulder"} <= regions
    baked = bake_clip(clip, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    # Every leg joint actually moves.
    for joint_id in ("hip_left", "knee_left", "ankle_left"):
        series = baked.joint_series[joint_id]
        assert max(abs(pose[1]) for pose in series) > 1.0, joint_id


def test_arms_swing_opposite_the_legs():
    articulation, *_ = _general(ROBOT, ObjectFamily.MECHANICAL_FIGURE, "robot")
    clip = build_walk(articulation, style=NEUTRAL_STYLE,
                      family="mechanical_figure")
    channels = {
        (c.region, c.side): c for c in clip.channels
        if c.region in ("hip", "shoulder")
    }
    left_hip = channels[("hip", "left")]
    left_shoulder = channels[("shoulder", "left")]

    def at(channel, time):
        from motion_engine.sampler import _sample_channel
        return _sample_channel(channel, time)[1]

    # Sampled across the cycle the two run against each other more often
    # than with each other.
    opposed = sum(
        1 for step in range(20)
        if at(left_hip, step / 20) * at(left_shoulder, step / 20) < 0
    )
    assert opposed > 10


def test_walk_declares_alternating_foot_contact():
    articulation, *_ = _general(ROBOT, ObjectFamily.MECHANICAL_FIGURE, "robot")
    clip = build_walk(articulation, style=NEUTRAL_STYLE,
                      family="mechanical_figure")
    sides = {contact.side for contact in clip.contacts}
    assert sides == {"left", "right"}
    left = [c for c in clip.contacts if c.side == "left"]
    right = [c for c in clip.contacts if c.side == "right"]
    assert left and right
    # The two feet are not planted over the same window.
    assert left[0].start_time != right[0].start_time


def test_foot_slide_is_measured_and_repaired():
    articulation, names, locations, parents = _general(
        ROBOT, ObjectFamily.MECHANICAL_FIGURE, "robot"
    )
    clip = build_walk(articulation, style=NEUTRAL_STYLE,
                      family="mechanical_figure")
    repaired, info = repair_locomotion(
        clip, articulation, object_names=names, member_locations=locations,
    )
    assert info["applied"] is True
    assert info["slide_after"] < info["slide_before"]

    baked = bake_clip(repaired, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    report = validate_motion(repaired, baked, articulation)
    assert report.contact_metrics
    for metric in report.contact_metrics:
        assert metric.within_tolerance, (metric.label, metric.max_slide)


def test_repair_produces_real_root_travel():
    articulation, names, locations, _ = _general(
        ROBOT, ObjectFamily.MECHANICAL_FIGURE, "robot"
    )
    clip = build_walk(articulation, style=NEUTRAL_STYLE,
                      family="mechanical_figure")
    repaired, _ = repair_locomotion(
        clip, articulation, object_names=names, member_locations=locations,
    )
    assert repaired.root.sampled_forward
    assert repaired.root.distance > .2, "a walk must actually travel"


def test_limb_stride_balancing_equalises_the_limbs():
    articulation, names, locations, _ = _creature()
    clip = build_walk(articulation, style=NEUTRAL_STYLE, family="creature")
    _, info = balance_limb_stride(
        clip, articulation, object_names=names, member_locations=locations,
    )
    if info["applied"]:
        assert set(info["scales"]) == set(info["measured"])
        assert all(.5 < scale < 2.0 for scale in info["scales"].values())


def test_quadruped_walk_uses_all_four_limbs():
    articulation, *_ = _creature()
    clip = build_walk(articulation, style=NEUTRAL_STYLE, family="creature")
    sides = {contact.side for contact in clip.contacts}
    assert {"front_left", "front_right", "back_left", "back_right"} <= sides


# --- reference-inspired action ---------------------------------------------

def test_reference_action_leads_from_the_body_and_trails_the_chain():
    articulation, names, locations, parents = _creature()
    clip = build_reference_action(articulation, style=NEUTRAL_STYLE)
    lags = {channel.region: channel.lag for channel in clip.channels}
    # Motion propagates outward from the root.
    assert lags["root"] < lags["chest"] < lags["neck"]
    assert any(chain.region == "tail" for chain in clip.chains)

    baked = bake_clip(clip, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    report = validate_motion(clip, baked, articulation)
    assert report.valid, report.warnings


def test_reference_action_anticipates_against_the_action():
    articulation, *_ = _creature()
    clip = build_reference_action(articulation, style=NEUTRAL_STYLE)
    root = next(c for c in clip.channels if c.region == "root")
    # The second key moves opposite the third: wind up, then strike.
    assert root.keys[1].value[2] * root.keys[2].value[2] < 0


def test_style_fractions_drive_the_phase_structure():
    articulation, *_ = _creature()
    energetic = MotionStyleSpecification(
        style_id="fast", energy=StyleLevel.HIGH, anticipation_fraction=.1,
        action_fraction=.6, follow_through_fraction=.2, settle_fraction=.1,
        chain_delay=.2, chain_damping=.3, acceleration_bias=.7,
        silhouette_change_target=.8, overshoot=.1,
        camera_pacing=StyleLevel.HIGH,
    )
    clip = build_reference_action(articulation, style=energetic)
    anticipation = next(p for p in clip.phases if p.kind.value == "anticipation")
    assert anticipation.end_time == pytest.approx(.1, abs=1e-6)
    assert clip.style_id == "fast"


# --- arm actions ------------------------------------------------------------

@pytest.mark.parametrize("action", ["wave", "point"])
def test_arm_actions_drive_shoulder_and_elbow(action):
    articulation, names, locations, parents = _general(
        ROBOT, ObjectFamily.MECHANICAL_FIGURE, "robot"
    )
    clip = build_arm_action(articulation, action=action, style=NEUTRAL_STYLE)
    regions = {channel.region for channel in clip.channels}
    assert {"shoulder", "elbow"} <= regions
    baked = bake_clip(clip, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    report = validate_motion(clip, baked, articulation)
    assert report.valid, (report.excessive_acceleration, report.warnings)


def test_an_unsupported_arm_action_is_rejected():
    articulation, *_ = _general(ROBOT, ObjectFamily.MECHANICAL_FIGURE, "robot")
    with pytest.raises(ValueError):
        build_arm_action(articulation, action="backflip")


# --- vehicles and props -----------------------------------------------------

def test_vehicle_flight_moves_the_ship_itself():
    articulation, names, locations, parents = _general(
        SPACESHIP, ObjectFamily.VEHICLE, "spaceship"
    )
    clip = build_vehicle_flight(articulation, style=NEUTRAL_STYLE)
    baked = bake_clip(clip, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    # Not a camera trick: the hull's own position changes.
    positions = baked.object_positions["Obj_hull"]
    travel = max(
        abs(positions[-1][axis] - positions[0][axis]) for axis in range(3)
    )
    assert travel > .5
    assert validate_motion(clip, baked, articulation).valid


def test_every_part_of_a_vehicle_travels_with_the_hull():
    """A wing that no joint lists must still fly with the ship."""
    articulation, names, locations, parents = _general(
        SPACESHIP, ObjectFamily.VEHICLE, "spaceship"
    )
    clip = build_vehicle_flight(articulation, style=NEUTRAL_STYLE)
    baked = bake_clip(clip, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    assert len(baked.tracks) == len(names)


@pytest.mark.parametrize(
    "variant", ["cinematic_reveal", "floating_turn", "action_sweep"]
)
def test_prop_presentation_variants(variant):
    articulation, names, locations, parents = _general(
        SWORD, ObjectFamily.BLADED_TOOL, "sword"
    )
    clip = build_prop_cinematic(
        articulation, style=NEUTRAL_STYLE, variant=variant
    )
    baked = bake_clip(clip, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    assert validate_motion(clip, baked, articulation).valid


# --- sequencing -------------------------------------------------------------

def test_sequencing_lays_clips_end_to_end():
    articulation, *_ = _creature()
    idle = build_idle(articulation, style=NEUTRAL_STYLE, frame_count=24)
    flap = build_wing_flap(articulation, style=NEUTRAL_STYLE, frame_count=48)
    sequence = sequence_clips((idle, flap), sequence_id="demo")
    assert sequence.frame_start == 1
    assert sequence.frame_count == 72
    assert [entry.label for entry in sequence.entries] == ["idle", "wing_flap"]
    assert sequence.entries[1].frame_start == sequence.entries[0].frame_end + 1


def test_a_sequence_cannot_exceed_the_frame_ceiling():
    articulation, *_ = _creature()
    long_clip = build_wing_flap(
        articulation, style=NEUTRAL_STYLE, frame_count=200
    )
    with pytest.raises(ValueError):
        sequence_clips((long_clip, long_clip), sequence_id="too_long")


# --- validation and smoothness ---------------------------------------------

def test_joint_limit_violations_are_reported():
    articulation, names, locations, parents = _general(
        ROBOT, ObjectFamily.MECHANICAL_FIGURE, "robot"
    )
    # A hinge knee driven far past its single axis must be caught.
    clip = MotionClipSpecification(
        clip_id="illegal", subject_family="mechanical_figure",
        frame_start=1, frame_end=24, fps=24,
        channels=(MotionChannel(
            region="knee", side="left", kind=ChannelKind.ROTATION,
            keys=(MotionKey(0.0, (0, 0, 0)), MotionKey(1.0, (80.0, 0, 0))),
        ),),
    )
    baked = bake_clip(clip, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    report = validate_motion(clip, baked, articulation)
    assert not report.valid
    assert report.joint_limit_violations


def test_articulation_from_the_wrong_positions_is_caught():
    """Pivots that do not belong to the geometry tear the subject apart.

    The refined build stages its geometry away from the origin. Deriving the
    articulation from unstaged positions leaves every pivot metres from the
    part it drives, and the subject flies apart while joint limits, contacts
    and per-frame continuity all still look fine. Cohesion is what catches it.
    """
    from dataclasses import replace

    articulation, names, locations, parents = _general(
        ROBOT, ObjectFamily.MECHANICAL_FIGURE, "robot"
    )
    clip = build_walk(articulation, style=NEUTRAL_STYLE,
                      family="mechanical_figure")
    # Same subject, but every joint pivot displaced as a stage offset would.
    displaced = replace(articulation, joints=tuple(
        replace(joint, pivot=(joint.pivot[0] + 20.0, *joint.pivot[1:]))
        for joint in articulation.joints
    ))
    baked = bake_clip(clip, displaced, object_names=names,
                      member_locations=locations, component_parents=parents)
    report = validate_motion(clip, baked, displaced)
    assert not report.valid
    assert any("drifts" in finding for finding in report.discontinuities)


def test_a_correct_build_keeps_its_parts_together():
    articulation, names, locations, parents = _general(
        ROBOT, ObjectFamily.MECHANICAL_FIGURE, "robot"
    )
    clip = build_walk(articulation, style=NEUTRAL_STYLE,
                      family="mechanical_figure")
    baked = bake_clip(clip, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    report = validate_motion(clip, baked, articulation)
    assert not [f for f in report.discontinuities if "drifts" in f]


def test_the_refined_build_exposes_the_nodes_it_placed():
    """Motion must use these rather than re-deriving unstaged positions."""
    from shape_refinement_engine.pipeline import build_refined_plan
    from general_3d_engine import build_object

    build = build_refined_plan(
        build_object(ROBOT), job_id="job-n", revision_id="rev-n",
        budget="high", render_preview=False,
    )
    assert build.nodes
    # Staged away from the origin, which is exactly the trap.
    assert max(abs(node.location[0]) for node in build.nodes) > 1.0


def test_smoothness_is_measured_per_joint():
    articulation, names, locations, parents = _creature()
    clip = build_wing_flap(articulation, style=NEUTRAL_STYLE)
    baked = bake_clip(clip, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    metrics = measure_smoothness(baked)
    assert metrics
    flap = next(m for m in metrics if m.joint_id == "wing_root_left")
    assert flap.peak_angular_velocity > 0
    assert flap.reversal_count >= 2, "a beat reverses direction"
    assert flap.spike_count == 0, "smooth easing should not spike"


def test_motion_is_deterministic():
    articulation, names, locations, parents = _creature()
    clip = build_reference_action(articulation, style=NEUTRAL_STYLE)
    first = bake_clip(clip, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    second = bake_clip(clip, articulation, object_names=names,
                       member_locations=locations, component_parents=parents)
    assert first.tracks == second.tracks


# --- compilation to the controlled Tool ------------------------------------

def test_compiled_operations_only_use_the_controlled_motion_tool():
    articulation, names, locations, parents = _creature()
    clip = build_wing_flap(articulation, style=NEUTRAL_STYLE)
    baked = bake_clip(clip, articulation, object_names=names,
                      member_locations=locations, component_parents=parents)
    operations = compile_motion_operations(
        baked, plan_id="plan-1", job_id="job-1", revision_id="rev-1",
    )
    assert operations
    assert {op.tool_name for op in operations} == {"apply_semantic_motion"}
    for operation in operations:
        arguments = operation.arguments
        assert set(arguments) == {
            "plan_id", "job_id", "revision_id", "clip_id", "tracks",
            "frame_start", "frame_end", "fps", "interpolation",
        }
        assert arguments["interpolation"] in ("linear", "ease_in_out")
        for track in arguments["tracks"]:
            assert set(track) == {
                "object_name", "frames", "locations", "rotations_degrees"
            }


def test_the_motion_tool_rejects_malformed_payloads():
    from core.tools.animation import _validate

    base = {
        "plan_id": "plan-1", "job_id": "job-1", "revision_id": "rev-1",
        "clip_id": "flap", "frame_start": 1, "frame_end": 24, "fps": 24,
        "interpolation": "linear",
        "tracks": [{
            "object_name": "Obj", "frames": [1, 2],
            "locations": [[0, 0, 0], [0, 0, 0]],
            "rotations_degrees": [[0, 0, 0], [0, 0, 0]],
        }],
    }
    _validate("apply_semantic_motion", base)

    # Mismatched lengths, out-of-range frames, unordered frames and
    # out-of-range values are all refused.
    for mutation in (
        {"frames": [1], "locations": [[0, 0, 0], [0, 0, 0]],
         "rotations_degrees": [[0, 0, 0], [0, 0, 0]]},
        {"frames": [1, 99], "locations": [[0, 0, 0], [0, 0, 0]],
         "rotations_degrees": [[0, 0, 0], [0, 0, 0]]},
        {"frames": [2, 1], "locations": [[0, 0, 0], [0, 0, 0]],
         "rotations_degrees": [[0, 0, 0], [0, 0, 0]]},
        {"frames": [1, 2], "locations": [[0, 0, 0], [0, 0, 5000]],
         "rotations_degrees": [[0, 0, 0], [0, 0, 0]]},
        {"frames": [1, 2], "locations": [[0, 0, 0], [0, 0, 0]],
         "rotations_degrees": [[0, 0, 0], [0, 0, 900]]},
    ):
        payload = {**base, "tracks": [{"object_name": "Obj", **mutation}]}
        with pytest.raises(ValueError):
            _validate("apply_semantic_motion", payload)


def test_the_motion_tool_is_registered_and_declares_confirmation():
    from core.tools.animation import build_animation_tools

    tools = {tool.metadata.name: tool for tool in build_animation_tools()}
    assert "apply_semantic_motion" in tools
    metadata = tools["apply_semantic_motion"].metadata
    assert metadata.requires_confirmation
    assert metadata.mutates_scene
    schema = metadata.input_schema
    # No free-form path, expression or code field is accepted.
    assert set(schema["properties"]) == {
        "plan_id", "job_id", "revision_id", "clip_id", "tracks",
        "frame_start", "frame_end", "fps", "interpolation",
    }
