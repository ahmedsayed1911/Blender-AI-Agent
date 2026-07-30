"""Whole-body motion: vehicles, props and architecture.

A subject with no internal articulation still moves -- a ship banks, a blade
turns in a reveal, a building is presented by a moving camera. These clips
drive the root and the camera, using the same phases, easing and secondary
policies as articulated motion so the whole system shares one motion language.
"""

from __future__ import annotations

from reference_engine.models import NEUTRAL_STYLE, MotionStyleSpecification

from .clips import PITCH, ROLL, YAW, _axis_value, _energy_scale, _phases
from .models import (
    ChannelKind, Interpolation, MotionChannel, MotionClipSpecification,
    MotionKey, RootMotion, RootMotionKind, SecondaryMotionPolicy,
)

VEHICLE_PHASES = (
    "engine_start", "hover", "accelerate_forward", "banking_turn",
    "decelerate", "landing_approach",
)


def build_vehicle_flight(
    articulation, *, style: MotionStyleSpecification = NEUTRAL_STYLE,
    fps: int = 24, frame_start: int = 1, frame_count: int = 144,
) -> MotionClipSpecification:
    """A full flight beat: start, hover, accelerate, bank, decelerate, land.

    The ship's own transform carries the motion; the camera only complements
    it. Roll leads the turn and recovers late, and pitch answers acceleration,
    which is what makes the mass read.
    """
    scale = _energy_scale(style)
    # Phase marks across the clip, in the order the flight reads.
    start, hover, accelerate, bank, decelerate = .1, .22, .42, .66, .84
    bank_angle = 28.0 * scale
    channels = [
        # Roll: bank into the turn, recover afterwards -- deliberately late.
        MotionChannel(
            region="root", side="center", kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(accelerate, (0.0, 0.0, 0.0), Interpolation.EASE_IN_OUT),
                MotionKey(bank, _axis_value(ROLL, -bank_angle),
                          Interpolation.EASE_IN),
                MotionKey(decelerate, _axis_value(ROLL, -bank_angle * .35),
                          Interpolation.EASE_OUT),
                MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
            ),
            lag=0.0, label="bank_roll",
        ),
    ]
    # Pitch and yaw are separate channels on the same region: they accumulate,
    # so the ship noses up under acceleration while it turns.
    channels.append(MotionChannel(
        region="root", side="center", kind=ChannelKind.ROTATION,
        keys=(
            MotionKey(0.0, (0.0, 0.0, 0.0)),
            MotionKey(start, _axis_value(PITCH, 2.0), Interpolation.EASE_IN_OUT),
            MotionKey(accelerate, _axis_value(PITCH, -7.0 * scale),
                      Interpolation.EASE_IN),
            MotionKey(decelerate, _axis_value(PITCH, 6.0 * scale),
                      Interpolation.EASE_OUT),
            MotionKey(.94, _axis_value(PITCH, -2.0), Interpolation.EASE_IN_OUT),
            MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
        ),
        lag=style.chain_delay * .5, label="pitch_response",
    ))
    channels.append(MotionChannel(
        region="root", side="center", kind=ChannelKind.ROTATION,
        keys=(
            MotionKey(0.0, (0.0, 0.0, 0.0)),
            MotionKey(bank, _axis_value(YAW, 18.0 * scale),
                      Interpolation.EASE_IN_OUT),
            MotionKey(decelerate, _axis_value(YAW, 26.0 * scale),
                      Interpolation.EASE_OUT),
            MotionKey(1.0, _axis_value(YAW, 24.0 * scale),
                      Interpolation.SMOOTHERSTEP),
        ),
        lag=style.chain_delay * .8, label="turn_yaw",
    ))

    return MotionClipSpecification(
        clip_id="flight", subject_family="vehicle",
        frame_start=frame_start, frame_end=frame_start + frame_count - 1,
        fps=fps, channels=tuple(channels),
        root=RootMotion(
            kind=RootMotionKind.ARC_TURN, distance=3.2, lateral_distance=1.4,
            bob_amplitude=.16, bob_cycles=2.5,
            interpolation=Interpolation.EASE_IN_OUT,
        ),
        phases=_phases(style),
        secondary=SecondaryMotionPolicy(
            lag_fraction=min(.5, style.chain_delay), settle_cycles=1.4,
            damping=.55, overshoot=min(.08, style.overshoot * .5),
            applies_to=("root",),
        ),
        style_id=style.style_id, camera_orbit_degrees=30.0,
        description="Engine start, hover, acceleration, bank, decelerate, land.",
        notes=(
            "The ship's own transform moves; the camera only complements it.",
            "Roll leads the turn; recovery is deliberately late.",
        ),
    )


def build_prop_cinematic(
    articulation, *, style: MotionStyleSpecification = NEUTRAL_STYLE,
    fps: int = 24, frame_start: int = 1, frame_count: int = 96,
    variant: str = "cinematic_reveal",
) -> MotionClipSpecification:
    """Prop presentation: reveal, floating turn, or an action sweep."""
    scale = _energy_scale(style)
    phases = _phases(style)
    anticipation_end, action_end = phases[0].end_time, phases[1].end_time
    channels: list[MotionChannel] = []

    if variant == "cinematic_reveal":
        # Rise and settle while turning to present the silhouette.
        channels.append(MotionChannel(
            region="root", side="center", kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, _axis_value(YAW, -35.0)),
                MotionKey(anticipation_end, _axis_value(YAW, -28.0),
                          Interpolation.EASE_IN_OUT),
                MotionKey(action_end, _axis_value(YAW, 22.0),
                          Interpolation.EASE_IN),
                MotionKey(.9, _axis_value(YAW, 6.0), Interpolation.EASE_OUT),
                MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
            ),
            lag=0.0, label="reveal_turn",
        ))
        channels.append(MotionChannel(
            region="root", side="center", kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, _axis_value(PITCH, 14.0)),
                MotionKey(action_end, _axis_value(PITCH, -4.0 * scale),
                          Interpolation.EASE_OUT),
                MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
            ),
            lag=style.chain_delay * .4, label="reveal_tilt",
        ))
        root = RootMotion(
            kind=RootMotionKind.HOVER, distance=0.0, bob_amplitude=.22,
            bob_cycles=1.0, interpolation=Interpolation.EASE_OUT,
        )
    elif variant == "floating_turn":
        channels.append(MotionChannel(
            region="root", side="center", kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(.5, _axis_value(YAW, 90.0), Interpolation.LINEAR),
                MotionKey(1.0, _axis_value(YAW, 180.0), Interpolation.LINEAR),
            ),
            lag=0.0, label="floating_turn",
        ))
        root = RootMotion(
            kind=RootMotionKind.HOVER, bob_amplitude=.1, bob_cycles=1.0,
            interpolation=Interpolation.EASE_IN_OUT,
        )
    elif variant == "action_sweep":
        # A draw: wind up against the sweep, cut through, overshoot, recover.
        channels.append(MotionChannel(
            region="root", side="center", kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(anticipation_end, _axis_value(YAW, -32.0 * scale),
                          Interpolation.EASE_IN_OUT),
                MotionKey(action_end, _axis_value(YAW, 96.0 * scale),
                          Interpolation.EASE_IN),
                MotionKey(min(1.0, action_end + .12),
                          _axis_value(YAW, 108.0 * scale),
                          Interpolation.EASE_OUT),
                MotionKey(1.0, _axis_value(YAW, 92.0 * scale),
                          Interpolation.SMOOTHERSTEP),
            ),
            lag=0.0, label="sweep_yaw",
        ))
        channels.append(MotionChannel(
            region="root", side="center", kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(anticipation_end, _axis_value(ROLL, 12.0),
                          Interpolation.EASE_IN_OUT),
                MotionKey(action_end, _axis_value(ROLL, -18.0 * scale),
                          Interpolation.EASE_IN),
                MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
            ),
            lag=style.chain_delay * .5, label="sweep_roll",
        ))
        root = RootMotion(
            kind=RootMotionKind.HOVER, bob_amplitude=.14, bob_cycles=1.5,
            interpolation=Interpolation.EASE_IN_OUT,
        )
    else:
        raise ValueError(f"Unsupported prop variant: {variant}")

    return MotionClipSpecification(
        clip_id=variant, subject_family="bladed_tool",
        frame_start=frame_start, frame_end=frame_start + frame_count - 1,
        fps=fps, channels=tuple(channels), root=root, phases=phases,
        secondary=SecondaryMotionPolicy(
            lag_fraction=min(.5, style.chain_delay * .6), settle_cycles=1.3,
            damping=.5, overshoot=min(.12, style.overshoot * .7),
            applies_to=("root",),
        ),
        style_id=style.style_id, camera_orbit_degrees=20.0,
        description=f"Prop presentation: {variant.replace('_', ' ')}.",
    )


def build_architecture_cinematic(
    articulation, *, style: MotionStyleSpecification = NEUTRAL_STYLE,
    fps: int = 24, frame_start: int = 1, frame_count: int = 120,
    gate_region: str | None = None,
) -> MotionClipSpecification:
    """Environmental presentation: the camera moves, the building does not.

    A building is not animated as a body. If the structure happens to carry a
    semantically movable element -- a gate leaf -- that one part may swing;
    otherwise the clip is pure camera work.
    """
    channels: list[MotionChannel] = []
    if gate_region:
        channels.append(MotionChannel(
            region=gate_region, side="center", kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(.35, (0.0, 0.0, 0.0), Interpolation.EASE_IN_OUT),
                MotionKey(.75, _axis_value(YAW, 62.0), Interpolation.EASE_IN_OUT),
                MotionKey(1.0, _axis_value(YAW, 66.0), Interpolation.EASE_OUT),
            ),
            lag=0.0, label="gate_open",
        ))
    return MotionClipSpecification(
        clip_id="cinematic", subject_family="architecture",
        frame_start=frame_start, frame_end=frame_start + frame_count - 1,
        fps=fps, channels=tuple(channels), root=RootMotion(),
        phases=_phases(style), style_id=style.style_id,
        camera_orbit_degrees=68.0,
        description="Camera dolly/orbit presentation of a structure.",
        notes=(
            "The building itself does not move; this is camera work.",
            "A gate leaf swings only where one exists semantically.",
        ),
    )
