"""Deterministic repair of locomotion against measured contact.

A walk cycle's root travel and its leg swing have to agree. Guessing a stride
makes planted feet slide; the fix is to measure what the legs actually do and
set the root travel to match, then re-measure. No simulation, no solver.
"""

from __future__ import annotations

import statistics
from dataclasses import replace

from .models import MotionClipSpecification, RootMotion, RootMotionKind
from .sampler import bake_clip
from .validation import measure_contacts

# The measured stride is scaled by this: a foot that plants slightly before it
# reaches full extension carries the body a fraction less than its swing.
STRIDE_EFFICIENCY = 1.0


def measure_stride(
    clip: MotionClipSpecification, articulation, *, object_names, member_locations,
) -> float:
    """How far the planted feet travel per cycle with no root motion.

    With the root held still, a stance foot slides backwards under the body by
    exactly the distance the body should have moved forwards. That distance is
    the stride the leg animation actually produces.
    """
    stationary = replace(clip, root=RootMotion(
        kind=RootMotionKind.STATIONARY,
        bob_amplitude=clip.root.bob_amplitude,
        bob_cycles=clip.root.bob_cycles,
        lateral_shift=clip.root.lateral_shift,
    ))
    baked = bake_clip(
        stationary, articulation, object_names=object_names,
        member_locations=member_locations,
    )
    drifts = []
    for contact in clip.contacts:
        series = baked.contact_series.get(contact.label)
        if not series or len(series) < 2:
            continue
        span = max(1, len(series) - 1)
        planted = [
            position for index, position in enumerate(series)
            if contact.start_time <= index / span <= contact.end_time
        ]
        if len(planted) < 2:
            continue
        # Forward axis only: lateral drift is weight shift, not stride.
        drifts.append(abs(planted[-1][0] - planted[0][0]))
    if not drifts:
        return 0.0
    return sum(drifts) / len(drifts)


def extract_root_curve(
    clip: MotionClipSpecification, articulation, *, object_names,
    member_locations,
) -> tuple[float, ...]:
    """Derive the forward curve that holds each planted foot still.

    With the root stationary, a stance foot slides backwards under the body.
    Cancelling that slide frame by frame -- and carrying the accumulated
    offset across each hand-off to the next foot -- gives the root motion the
    leg animation actually implies.
    """
    stationary = replace(clip, root=RootMotion(
        kind=RootMotionKind.STATIONARY,
        bob_amplitude=clip.root.bob_amplitude,
        bob_cycles=clip.root.bob_cycles,
        lateral_shift=clip.root.lateral_shift,
    ))
    baked = bake_clip(
        stationary, articulation, object_names=object_names,
        member_locations=member_locations,
    )
    frames = clip.frame_count
    span = max(1, frames - 1)

    # Every contact planted on each frame. A quadruped plants its front and
    # rear pairs a quarter-cycle apart, so following a single foot leaves the
    # other pair sliding; averaging the backward drift of all planted feet is
    # the compromise that minimises it for all of them at once.
    planted: list[list[str]] = [[] for _ in range(frames)]
    for contact in clip.contacts:
        if contact.label not in baked.contact_series:
            continue
        for index in range(frames):
            if contact.start_time <= index / span <= contact.end_time:
                planted[index].append(contact.label)

    curve = [0.0] * frames
    offset = 0.0
    for index in range(frames):
        if index == 0:
            curve[index] = offset
            continue
        # Only feet planted across *both* frames describe a real drift.
        shared = set(planted[index]) & set(planted[index - 1])
        drifts = []
        for label in sorted(shared):
            series = baked.contact_series.get(label) or ()
            if index < len(series):
                drifts.append(series[index - 1][0] - series[index][0])
        if drifts:
            offset += sum(drifts) / len(drifts)
        # With nothing planted the body coasts: hold the offset rather than
        # inventing travel.
        curve[index] = offset
    return tuple(round(value, 6) for value in curve)


def balance_limb_stride(
    clip: MotionClipSpecification, articulation, *, object_names,
    member_locations,
) -> tuple[MotionClipSpecification, dict]:
    """Make every limb carry the body the same distance per stance.

    A quadruped's front and rear legs sit at different distances from the body
    pivots, so identical joint angles move their feet different amounts. One
    root curve cannot then hold both pairs still. Scaling each limb's swing so
    all of them produce the same stride removes the disagreement at source.
    """
    stationary = replace(clip, root=RootMotion(kind=RootMotionKind.STATIONARY))
    baked = bake_clip(
        stationary, articulation, object_names=object_names,
        member_locations=member_locations,
    )
    span = max(1, clip.frame_count - 1)
    drift_by_side: dict[str, list[float]] = {}
    for contact in clip.contacts:
        series = baked.contact_series.get(contact.label)
        if not series:
            continue
        inside = [
            series[index] for index in range(len(series))
            if contact.start_time <= index / span <= contact.end_time
        ]
        # A truncated window understates the stride; ignore partial plants.
        if len(inside) < max(3, int(span * (contact.end_time - contact.start_time) * .8)):
            continue
        drift_by_side.setdefault(contact.side, []).append(
            abs(inside[0][0] - inside[-1][0])
        )
    measured = {
        side: statistics.fmean(values)
        for side, values in drift_by_side.items() if values
    }
    if len(measured) < 2:
        return clip, {"applied": False, "reason": "too few measurable limbs"}

    target = statistics.median(list(measured.values()))
    scales = {
        side: (target / value if value > 1e-6 else 1.0)
        for side, value in measured.items()
    }
    if all(abs(scale - 1.0) < .02 for scale in scales.values()):
        return clip, {"applied": False, "reason": "limbs already agree",
                      "measured": {k: round(v, 5) for k, v in measured.items()}}

    scaled_channels = []
    for channel in clip.channels:
        scale = scales.get(channel.side)
        if scale is None or channel.region not in ("hip", "knee", "ankle"):
            scaled_channels.append(channel)
            continue
        scaled_channels.append(replace(channel, keys=tuple(
            replace(key, value=tuple(axis * scale for axis in key.value))
            for key in channel.keys
        )))
    return replace(clip, channels=tuple(scaled_channels)), {
        "applied": True,
        "target_stride": round(target, 5),
        "measured": {k: round(v, 5) for k, v in measured.items()},
        "scales": {k: round(v, 4) for k, v in scales.items()},
    }


def repair_locomotion(
    clip: MotionClipSpecification, articulation, *, object_names,
    member_locations, cycles: int = 2,
) -> tuple[MotionClipSpecification, dict]:
    """Match root travel to the measured stride and report the correction."""
    if not clip.contacts or clip.root.kind is RootMotionKind.STATIONARY:
        return clip, {"applied": False, "reason": "clip has no planted contact"}

    before = _worst_slide(
        clip, articulation, object_names, member_locations
    )
    # Equalise the limbs: a root curve can only hold feet that agree on how
    # far the body travels.
    clip, balance = balance_limb_stride(
        clip, articulation, object_names=object_names,
        member_locations=member_locations,
    )
    stride = measure_stride(
        clip, articulation, object_names=object_names,
        member_locations=member_locations,
    )
    if stride <= 1e-6:
        return clip, {
            "applied": False, "reason": "leg swing produces no stride",
            "slide_before": before,
        }

    curve = extract_root_curve(
        clip, articulation, object_names=object_names,
        member_locations=member_locations,
    )
    corrected = replace(clip, root=replace(
        clip.root, distance=round(abs(curve[-1]) if curve else 0.0, 5),
        sampled_forward=curve,
    ))
    after = _worst_slide(
        corrected, articulation, object_names, member_locations
    )

    # The root curve is a single compromise across every planted limb. Where
    # limbs still disagree -- a quadruped's front and rear pairs -- the legs
    # themselves absorb the difference through bounded two-bone IK.
    from .footlock import solve_foot_locks

    _, overrides, contact = solve_foot_locks(
        corrected, articulation, object_names=object_names,
        member_locations=member_locations,
    )
    locked_slide = after
    if overrides:
        locked_slide = _worst_slide(
            corrected, articulation, object_names, member_locations,
            pose_overrides=overrides,
        )
        if locked_slide <= after:
            return corrected, {
                "applied": True,
                "method": "stride balanced, root curve from contact, "
                          "then two-bone IK foot lock",
                "limb_balance": balance,
                "measured_stride_per_cycle": round(stride, 5),
                "root_distance_before": clip.root.distance,
                "root_distance_after": corrected.root.distance,
                "slide_before": before, "slide_after_root_curve": after,
                "slide_after": locked_slide,
                "foot_lock": contact.summary(),
                "pose_overrides": overrides,
            }
        contact = replace(
            contact, applied=False,
            reason="IK lock did not reduce sliding; not applied",
        )
    # Only keep the correction if it actually helps.
    if after > before:
        return clip, {
            "applied": False, "reason": "correction did not reduce sliding",
            "slide_before": before, "slide_rejected": after,
            "measured_stride": round(stride, 5),
        }
    return corrected, {
        "applied": True,
        "method": "limb stride balanced, then root curve from contact",
        "limb_balance": balance,
        "measured_stride_per_cycle": round(stride, 5),
        "root_distance_before": clip.root.distance,
        "root_distance_after": corrected.root.distance,
        "slide_before": before, "slide_after": after,
    }


def _worst_slide(clip, articulation, object_names, member_locations,
                 pose_overrides=None) -> float:
    baked = bake_clip(
        clip, articulation, object_names=object_names,
        member_locations=member_locations, pose_overrides=pose_overrides,
    )
    metrics = measure_contacts(clip, baked)
    return round(max((metric.max_slide for metric in metrics), default=0.0), 5)
