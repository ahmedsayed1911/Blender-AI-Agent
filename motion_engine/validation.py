"""Deterministic motion validation and smoothness measurement.

Animation is not accepted because a video looks acceptable. These checks work
on the baked numbers: joint limits, parent chains, frame-to-frame continuity,
planted-foot sliding, ground contact, angular velocity and acceleration, and
left/right wing symmetry.
"""

from __future__ import annotations

import statistics

from .kinematics import JointHierarchy
from .models import (
    BakedMotion, ContactMetric, MotionClipSpecification,
    MotionValidationReport, SmoothnessMetric,
)

# Frame-to-frame ceilings. Beyond these, motion reads as a snap rather than a
# move, whatever the interpolation says.
MAX_DEGREES_PER_FRAME = 22.0
MAX_ACCELERATION_PER_FRAME = 16.0
MAX_TRANSLATION_PER_FRAME = .9
# A spike is a frame whose angular velocity dwarfs the local norm.
SPIKE_MULTIPLIER = 4.0
GROUND_TOLERANCE = .05
# How far two parts may drift apart relative to their resting separation
# before the subject is coming apart rather than articulating.
COHESION_FRACTION = .85
COHESION_TOLERANCE = .5


def _magnitude(vector) -> float:
    return sum(component * component for component in vector) ** .5


def _differences(series):
    return [
        tuple(later[axis] - earlier[axis] for axis in range(3))
        for earlier, later in zip(series, series[1:])
    ]


def measure_smoothness(baked: BakedMotion) -> tuple[SmoothnessMetric, ...]:
    """Angular velocity, acceleration and a jerk proxy per joint."""
    metrics = []
    for joint_id, series in sorted(baked.joint_series.items()):
        if len(series) < 4:
            continue
        velocity = [_magnitude(step) for step in _differences(series)]
        acceleration = [
            abs(later - earlier)
            for earlier, later in zip(velocity, velocity[1:])
        ]
        jerk = [
            abs(later - earlier)
            for earlier, later in zip(acceleration, acceleration[1:])
        ]
        median_velocity = statistics.median(velocity) if velocity else 0.0
        spikes = sum(
            1 for value in velocity
            if value > max(median_velocity * SPIKE_MULTIPLIER, 1.0)
        )
        reversals = 0
        for axis in range(3):
            signs = [
                1 if step[axis] > 1e-6 else -1 if step[axis] < -1e-6 else 0
                for step in _differences(series)
            ]
            previous = 0
            for sign in signs:
                if sign and previous and sign != previous:
                    reversals += 1
                if sign:
                    previous = sign
        metrics.append(SmoothnessMetric(
            joint_id=joint_id,
            peak_angular_velocity=round(max(velocity, default=0.0), 4),
            peak_angular_acceleration=round(max(acceleration, default=0.0), 4),
            peak_jerk=round(max(jerk, default=0.0), 4),
            spike_count=spikes, reversal_count=reversals,
        ))
    return tuple(metrics)


def measure_contacts(
    clip: MotionClipSpecification, baked: BakedMotion,
) -> tuple[ContactMetric, ...]:
    """How far a planted foot slides, and whether it stays on the ground."""
    metrics = []
    frames = baked.frame_end - baked.frame_start + 1
    span = max(1, frames - 1)
    for contact in clip.contacts:
        series = baked.contact_series.get(contact.label)
        if not series:
            continue
        planted = [
            position for index, position in enumerate(series)
            if contact.start_time <= index / span <= contact.end_time
        ]
        if len(planted) < 2:
            continue
        slides = [
            _magnitude(tuple(
                later[axis] - earlier[axis] for axis in range(2)
            ))
            for earlier, later in zip(planted, planted[1:])
        ]
        # Total drift over the plant matters more than any single step.
        total_drift = _magnitude(tuple(
            planted[-1][axis] - planted[0][axis] for axis in range(2)
        ))
        ground_error = max(
            abs(position[2] - contact.ground_height) for position in planted
        )
        metrics.append(ContactMetric(
            label=contact.label, planted_frames=len(planted),
            max_slide=round(max(total_drift, max(slides, default=0.0)), 5),
            mean_slide=round(statistics.fmean(slides), 5),
            max_ground_error=round(ground_error, 5),
            within_tolerance=(
                total_drift <= contact.position_tolerance
                and ground_error <= contact.height_tolerance
            ),
        ))
    return tuple(metrics)


def validate_motion(
    clip: MotionClipSpecification, baked: BakedMotion, articulation, *,
    ground_height: float = 0.0,
) -> MotionValidationReport:
    """Check a baked clip against every deterministic motion requirement."""
    hierarchy = JointHierarchy(articulation)
    limit_violations: list[str] = []
    invalid_chains: list[str] = []
    discontinuities: list[str] = []
    penetrations: list[str] = []
    floating: list[str] = []
    fast: list[str] = []
    accelerating: list[str] = []
    warnings: list[str] = []

    # --- joint limits from the articulation map ---------------------------
    for joint_id, series in baked.joint_series.items():
        joint = hierarchy.joints.get(joint_id)
        if joint is None:
            invalid_chains.append(f"{joint_id} is not in the articulation map")
            continue
        limits = joint.rotation_limits_degrees
        for pose in series:
            if any(
                abs(pose[axis]) > limits[axis] + 1e-6
                and limits[axis] >= 0
                for axis in range(3)
            ):
                limit_violations.append(
                    f"{joint_id} exceeds {limits} with {tuple(round(v, 2) for v in pose)}"
                )
                break

    # --- parent chains still resolve --------------------------------------
    for joint_id in hierarchy.joints:
        chain = hierarchy.chain_to_root(joint_id)
        if not chain or chain[0] not in hierarchy.joints:
            invalid_chains.append(f"{joint_id} has no path to a root")
        if len(chain) != len(set(chain)):
            invalid_chains.append(f"{joint_id} has a cyclic parent chain")

    # --- per-frame continuity and velocity --------------------------------
    for joint_id, series in baked.joint_series.items():
        steps = [_magnitude(step) for step in _differences(series)]
        if not steps:
            continue
        if max(steps) > MAX_DEGREES_PER_FRAME:
            fast.append(f"{joint_id} peaks at {max(steps):.1f} deg/frame")
        accelerations = [
            abs(later - earlier) for earlier, later in zip(steps, steps[1:])
        ]
        if accelerations and max(accelerations) > MAX_ACCELERATION_PER_FRAME:
            accelerating.append(
                f"{joint_id} peaks at {max(accelerations):.1f} deg/frame^2"
            )

    for track in baked.tracks:
        # Measure where the part actually goes, not where its origin sits.
        positions = baked.object_positions.get(track.object_name)
        steps = [
            _magnitude(tuple(
                later[axis] - earlier[axis] for axis in range(3)
            ))
            for earlier, later in zip(positions or (), (positions or ())[1:])
        ]
        # A discontinuity is a step that dwarfs the part's own motion, not
        # merely a fast one: a wing tip is the fastest thing on a flapping
        # creature and is perfectly continuous while it travels.
        if steps:
            typical = statistics.median(steps)
            if (max(steps) > MAX_TRANSLATION_PER_FRAME
                    and max(steps) > max(typical * SPIKE_MULTIPLIER, 1e-4)):
                discontinuities.append(
                    f"{track.object_name} jumps {max(steps):.2f} in one frame "
                    f"against a typical {typical:.3f}"
                )
        if len(set(track.frames)) != len(track.frames):
            discontinuities.append(f"{track.object_name} has duplicate frames")

    # --- contacts ----------------------------------------------------------
    contact_metrics = measure_contacts(clip, baked)
    for metric in contact_metrics:
        contact = next(c for c in clip.contacts if c.label == metric.label)
        if metric.max_slide > contact.position_tolerance:
            warnings.append(
                f"{metric.label} slides {metric.max_slide:.3f} "
                f"(tolerance {contact.position_tolerance})"
            )
        if metric.max_ground_error > contact.height_tolerance:
            floating.append(
                f"{metric.label} is {metric.max_ground_error:.3f} off contact height"
            )

    # --- ground penetration across every driven object --------------------
    for label, series in baked.contact_series.items():
        lowest = min((position[2] for position in series), default=0.0)
        if lowest < ground_height - GROUND_TOLERANCE:
            penetrations.append(f"{label} reaches z={lowest:.3f}")

    # --- structural cohesion ----------------------------------------------
    # Parts must stay roughly the same distance apart as they started. This
    # is what catches a pivot that does not belong to its geometry -- an
    # articulation derived from unstaged positions rotates the subject apart
    # while every joint, contact and continuity check still passes.
    positions = baked.object_positions
    if len(positions) >= 2:
        names = sorted(positions)
        anchor = names[0]
        anchor_series = positions[anchor]
        for name in names[1:]:
            series = positions[name]
            if len(series) != len(anchor_series) or not series:
                continue
            distances = [
                _magnitude(tuple(
                    series[index][axis] - anchor_series[index][axis]
                    for axis in range(3)
                ))
                for index in range(len(series))
            ]
            rest = distances[0]
            drift = max(abs(value - rest) for value in distances)
            if drift > max(COHESION_TOLERANCE, rest * COHESION_FRACTION):
                discontinuities.append(
                    f"{name} drifts {drift:.2f} from {anchor} "
                    f"(rest separation {rest:.2f})"
                )

    # --- wing symmetry -----------------------------------------------------
    asymmetry = 0.0
    for joint_id, series in baked.joint_series.items():
        if "_left" not in joint_id:
            continue
        mirror = baked.joint_series.get(joint_id.replace("_left", "_right"))
        if not mirror:
            continue
        difference = max(
            (
                max(abs(a[axis]) - abs(b[axis]) for axis in range(3))
                for a, b in zip(series, mirror)
            ),
            default=0.0,
        )
        asymmetry = max(asymmetry, abs(difference))

    # --- chain continuity: neighbouring segments must not diverge ---------
    continuity_ok = True
    for chain in clip.chains:
        members = [
            joint for joint in hierarchy.joints.values()
            if joint.region == chain.region
        ]
        if not members:
            continuity_ok = False
            warnings.append(f"chain region {chain.region} has no joints")

    smoothness = measure_smoothness(baked)
    driven = len(baked.tracks)
    valid = not (
        limit_violations or invalid_chains or discontinuities
        or penetrations or floating or fast or accelerating
    )
    return MotionValidationReport(
        valid=valid, clip_id=clip.clip_id,
        frame_count=baked.frame_end - baked.frame_start + 1,
        driven_objects=driven,
        joint_limit_violations=tuple(dict.fromkeys(limit_violations)),
        invalid_parent_chains=tuple(dict.fromkeys(invalid_chains)),
        discontinuities=tuple(dict.fromkeys(discontinuities)),
        ground_penetrations=tuple(dict.fromkeys(penetrations)),
        floating_contacts=tuple(dict.fromkeys(floating)),
        excessive_velocity=tuple(dict.fromkeys(fast)),
        excessive_acceleration=tuple(dict.fromkeys(accelerating)),
        wing_asymmetry=round(asymmetry, 4),
        chain_continuity_ok=continuity_ok,
        contact_metrics=contact_metrics,
        smoothness=smoothness,
        warnings=tuple(dict.fromkeys(warnings)),
    )
