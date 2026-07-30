"""Semantic clip authoring.

Clips are written against articulation *regions*, so one builder serves any
subject that has the regions it needs. There is no DragonWalkGenerator and no
RobotWaveGenerator: a quadruped and a biped both walk through
:func:`build_walk`, which asks the articulation map which limbs exist.

Every clip's phase proportions, chain delay, easing bias and overshoot come
from a :class:`MotionStyleSpecification` -- normally the one derived from the
supplied reference clip -- so the reference influences timing and energy
everywhere without being baked into any single subject.
"""

from __future__ import annotations

from reference_engine.models import (
    NEUTRAL_STYLE, MotionStyleSpecification, StyleLevel,
)

from .models import (
    ChainMotion, ChannelKind, ContactEvent, Interpolation, MotionChannel,
    MotionClipSpecification, MotionKey, MotionPhase, PhaseKind, RootMotion,
    RootMotionKind, SecondaryMotionPolicy,
)

# Rotation axes, named by what they do to a subject facing +X.
PITCH = 1   # swing forward/back  (Y)
ROLL = 0    # tilt left/right     (X)
YAW = 2     # turn left/right     (Z)

# A limb's stance begins a quarter-cycle after its swing phase starts: that is
# where the hip reaches its forward extreme and begins driving the body.
STANCE_PHASE_OFFSET = .25


def _regions(articulation) -> set[str]:
    return set(articulation.regions)


def _sides(articulation, region: str) -> tuple[str, ...]:
    return tuple(sorted({
        joint.side for joint in articulation.joints if joint.region == region
    }))


def _limit(articulation, region: str, axis: int, fallback: float = 20.0) -> float:
    for joint in articulation.joints:
        if joint.region == region:
            return float(joint.rotation_limits_degrees[axis])
    return fallback


def _axis_value(axis: int, degrees: float) -> tuple[float, float, float]:
    value = [0.0, 0.0, 0.0]
    value[axis] = degrees
    return tuple(value)  # type: ignore[return-value]


def _phases(style: MotionStyleSpecification) -> tuple[MotionPhase, ...]:
    """Phase windows in clip time, proportioned by the style profile."""
    anticipation = style.anticipation_fraction
    action = style.action_fraction
    follow = style.follow_through_fraction
    marks = (
        0.0, anticipation, anticipation + action,
        anticipation + action + follow, 1.0,
    )
    return (
        MotionPhase(PhaseKind.ANTICIPATION, marks[0], marks[1],
                    Interpolation.EASE_IN_OUT),
        MotionPhase(PhaseKind.ACTION, marks[1], marks[2], Interpolation.EASE_IN),
        MotionPhase(PhaseKind.FOLLOW_THROUGH, marks[2], marks[3],
                    Interpolation.EASE_OUT),
        MotionPhase(PhaseKind.SETTLE, marks[3], marks[4],
                    Interpolation.SMOOTHERSTEP),
    )


def _secondary(style: MotionStyleSpecification, regions=()) -> SecondaryMotionPolicy:
    return SecondaryMotionPolicy(
        lag_fraction=min(.5, style.chain_delay),
        settle_cycles=1.2 + (0.8 if style.energy is StyleLevel.HIGH else 0.0),
        damping=style.chain_damping,
        overshoot=min(.35, style.overshoot),
        applies_to=tuple(regions),
    )


def _energy_scale(style: MotionStyleSpecification) -> float:
    return {
        StyleLevel.LOW: .72, StyleLevel.MEDIUM: .88, StyleLevel.HIGH: 1.0,
    }[style.energy]


# --------------------------------------------------------------------------
# Wing flap
# --------------------------------------------------------------------------

def build_wing_flap(
    articulation, *, style: MotionStyleSpecification = NEUTRAL_STYLE,
    fps: int = 24, cycles: int = 2, frame_start: int = 1,
    frame_count: int = 72,
) -> MotionClipSpecification:
    """A multi-joint flap: root leads, arm follows, tips lag.

    The wing is never rotated as one board -- ``wing_root``, ``wing_arm`` and
    ``wing_tip`` are driven separately, each lagging the one inboard of it,
    and the membrane fingers ride a delayed chain on top.
    """
    regions = _regions(articulation)
    if "wing_root" not in regions:
        raise ValueError("subject has no wing articulation")
    scale = _energy_scale(style)
    channels: list[MotionChannel] = []

    # Inboard joints lead; each outboard joint lags by the style's chain delay.
    ladder = (
        ("wing_root", 0.0, .92),
        ("wing_arm", style.chain_delay * .55, .78),
        ("wing_tip", style.chain_delay, .62),
    )
    for region, lag, share in ladder:
        if region not in regions:
            continue
        amplitude = _limit(articulation, region, ROLL, 40.0) * share * scale
        for side in _sides(articulation, region):
            # Left and right stay coordinated but not mathematically
            # identical: a tiny bounded phase difference keeps it alive.
            drift = .012 if side.endswith("left") else -.012
            mirror = 1.0 if side.endswith("left") else -1.0
            keys = [MotionKey(0.0, (0.0, 0.0, 0.0), Interpolation.EASE_IN_OUT)]
            for cycle in range(cycles):
                base = cycle / cycles
                step = 1.0 / cycles
                # anticipation: a small lift against the coming downstroke
                keys.append(MotionKey(
                    min(1.0, base + step * .12 + drift),
                    _axis_value(ROLL, mirror * amplitude * .22),
                    Interpolation.EASE_IN_OUT,
                ))
                # downstroke: the fast part of the beat
                keys.append(MotionKey(
                    min(1.0, base + step * .42 + drift),
                    _axis_value(ROLL, -mirror * amplitude),
                    Interpolation.EASE_IN,
                ))
                # compression at the bottom
                keys.append(MotionKey(
                    min(1.0, base + step * .55 + drift),
                    _axis_value(ROLL, -mirror * amplitude * .86),
                    Interpolation.EASE_OUT,
                ))
                # upstroke
                keys.append(MotionKey(
                    min(1.0, base + step * .85 + drift),
                    _axis_value(ROLL, mirror * amplitude * .74),
                    Interpolation.EASE_IN_OUT,
                ))
            keys.append(MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.EASE_OUT))
            channels.append(MotionChannel(
                region=region, side=side, kind=ChannelKind.ROTATION,
                keys=tuple(keys), lag=lag, label=f"{region}_{side}_flap",
            ))

    # Body reaction: the chest compresses against the downstroke, the neck
    # stabilises the head, and the tail answers late.
    body = _body_reaction(articulation, style, cycles, scale)
    channels.extend(body)

    chains = []
    if "tail" in regions:
        chains.append(ChainMotion(
            region="tail", side="center",
            amplitude_degrees=_limit(articulation, "tail", YAW, 20.0) * .5,
            frequency=max(.5, cycles * .5), phase_delay=style.chain_delay,
            damping=style.chain_damping * .5, axis=(0.0, 0.0, 1.0),
            segment_count=5, influence_falloff=.86,
        ))

    return MotionClipSpecification(
        clip_id="wing_flap", subject_family="creature",
        frame_start=frame_start, frame_end=frame_start + frame_count - 1,
        fps=fps, channels=tuple(channels), chains=tuple(chains),
        root=RootMotion(
            kind=RootMotionKind.HOVER, bob_amplitude=.12,
            bob_cycles=float(cycles), interpolation=Interpolation.EASE_IN_OUT,
        ),
        phases=_phases(style),
        secondary=_secondary(style, ("wing_tip", "tail", "head")),
        loop=True, style_id=style.style_id,
        description="Multi-joint wing beat with lagging arm, tips and tail.",
        notes=(
            "wing_root leads, wing_arm and wing_tip lag by the style delay.",
            "Left and right differ by a bounded phase drift only.",
        ),
    )


def _body_reaction(articulation, style, cycles, scale):
    """Chest, neck and head answering a wing beat or a body action."""
    regions = _regions(articulation)
    channels = []
    if "chest" in regions:
        amount = _limit(articulation, "chest", PITCH, 30.0) * .3 * scale
        channels.append(MotionChannel(
            region="chest", side="center", kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(.25, _axis_value(PITCH, -amount), Interpolation.EASE_IN),
                MotionKey(.55, _axis_value(PITCH, amount * .6),
                          Interpolation.EASE_OUT),
                MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
            ),
            lag=style.chain_delay * .3, label="chest_reaction",
        ))
    if "head" in regions:
        # The head counter-rotates to stay level: stabilisation, not follow.
        amount = _limit(articulation, "head", PITCH, 24.0) * .35 * scale
        channels.append(MotionChannel(
            region="head", side="center", kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(.3, _axis_value(PITCH, amount), Interpolation.EASE_OUT),
                MotionKey(.7, _axis_value(PITCH, -amount * .5),
                          Interpolation.EASE_IN_OUT),
                MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
            ),
            lag=style.chain_delay * .8, label="head_stabilisation",
        ))
    return channels


# --------------------------------------------------------------------------
# Locomotion
# --------------------------------------------------------------------------

def build_walk(
    articulation, *, style: MotionStyleSpecification = NEUTRAL_STYLE,
    fps: int = 24, cycles: int = 2, frame_start: int = 1,
    frame_count: int = 96, stride: float = .9, family: str = "creature",
) -> MotionClipSpecification:
    """A contact-aware walk for whatever limbs the subject actually has.

    Bipeds get diagonal arm swing; quadrupeds get a diagonal gait. Both come
    from the same code: the limb sides are read from the articulation map.
    """
    regions = _regions(articulation)
    if not {"hip", "knee"} <= regions:
        raise ValueError("subject has no leg articulation to walk with")
    scale = _energy_scale(style)
    hip_sides = _sides(articulation, "hip")
    channels: list[MotionChannel] = []
    contacts: list[ContactEvent] = []

    hip_swing = min(_limit(articulation, "hip", PITCH, 34.0) * .62 * scale, 26.0)
    knee_bend = min(_limit(articulation, "knee", PITCH, 62.0) * .5 * scale, 34.0)
    ankle_roll = min(_limit(articulation, "ankle", PITCH, 62.0) * .22 * scale, 14.0)

    # A diagonal gait: each limb is half a cycle out of phase with its
    # opposite number, and a quadruped's front pair leads its rear pair.
    for side in hip_sides:
        offset = _gait_offset(side, hip_sides)
        channels.append(_limb_channel(
            "hip", side, hip_swing, offset, cycles, PITCH,
            Interpolation.EASE_IN_OUT, lag=0.0,
        ))
        if "knee" in regions:
            channels.append(_limb_channel(
                "knee", side, knee_bend, offset + .18, cycles, PITCH,
                Interpolation.EASE_IN_OUT, lag=style.chain_delay * .25,
                unsigned=True,
            ))
        if "ankle" in regions:
            channels.append(_limb_channel(
                "ankle", side, ankle_roll, offset + .3, cycles, PITCH,
                Interpolation.EASE_IN_OUT, lag=style.chain_delay * .4,
            ))
        # The foot is planted through the stance half of this limb's cycle.
        # Contact height comes from where the foot joint actually rests, not
        # from an assumed world zero: subjects are staged above the origin.
        contact_region = "ankle" if "ankle" in regions else "knee"
        rest_height = next(
            (
                float(joint.pivot[2]) for joint in articulation.joints
                if joint.region == contact_region and joint.side == side
            ),
            0.0,
        )
        # Without inverse kinematics a planted foot cannot be pinned exactly:
        # body bob and ankle roll move it a little. The tolerance is therefore
        # a fraction of the leg it belongs to, not a fixed number, so it means
        # the same thing on a robot and on a dragon.
        hip_height = next(
            (
                float(joint.pivot[2]) for joint in articulation.joints
                if joint.region == "hip" and joint.side == side
            ),
            rest_height + 1.0,
        )
        leg_span = max(.2, abs(hip_height - rest_height))
        # Stance is the half-cycle in which the hip swings from its forward
        # extreme back to its rear extreme -- that is when the foot is down and
        # carrying the body. The swing phase is the other half. Starting the
        # plant at the cycle origin instead put "contact" on the forward swing,
        # where the foot travels almost nowhere, so the measured stride
        # collapsed and the subject walked on the spot.
        for cycle in range(cycles):
            start = (cycle + offset + STANCE_PHASE_OFFSET) / cycles
            end = start + .5 / cycles
            if 0.0 <= start < min(1.0, end) <= 1.0:
                contacts.append(ContactEvent(
                    label=f"{side}_foot_contact_{cycle + 1}",
                    region=contact_region,
                    side=side, start_time=round(start, 4),
                    end_time=round(min(1.0, end), 4),
                    ground_height=round(rest_height, 5),
                    position_tolerance=round(max(.08, leg_span * .22), 4),
                    height_tolerance=round(max(.05, leg_span * .16), 4),
                ))

    # Arms swing opposite the legs on a biped.
    if "shoulder" in regions:
        arm_swing = min(
            _limit(articulation, "shoulder", PITCH, 34.0) * .5 * scale, 22.0
        )
        for side in _sides(articulation, "shoulder"):
            opposite = "right" if side.endswith("left") else "left"
            leg_side = next(
                (s for s in hip_sides if s.endswith(opposite)), hip_sides[0]
            )
            channels.append(_limb_channel(
                "shoulder", side, arm_swing,
                _gait_offset(leg_side, hip_sides), cycles, PITCH,
                Interpolation.EASE_IN_OUT, lag=style.chain_delay * .3,
            ))
            if "elbow" in regions:
                channels.append(_limb_channel(
                    "elbow", side,
                    min(_limit(articulation, "elbow", PITCH, 62.0) * .22, 16.0),
                    _gait_offset(leg_side, hip_sides) + .15, cycles, PITCH,
                    Interpolation.EASE_IN_OUT, lag=style.chain_delay * .5,
                    unsigned=True,
                ))

    # Torso counter-rotation against the stride.
    if "pelvis" in regions:
        channels.append(MotionChannel(
            region="pelvis", side="center", kind=ChannelKind.ROTATION,
            keys=_oscillation(
                min(_limit(articulation, "pelvis", YAW, 22.0) * .4, 9.0),
                cycles, YAW, 0.0,
            ),
            lag=0.0, label="pelvis_counter_rotation",
        ))
    if "chest" in regions:
        channels.append(MotionChannel(
            region="chest", side="center", kind=ChannelKind.ROTATION,
            keys=_oscillation(
                min(_limit(articulation, "chest", YAW, 22.0) * .35, 8.0),
                cycles, YAW, .5,
            ),
            lag=style.chain_delay * .3, label="chest_counter_rotation",
        ))
    if "head" in regions:
        # Head stabilisation: counter the body's yaw so the gaze stays put.
        channels.append(MotionChannel(
            region="head", side="center", kind=ChannelKind.ROTATION,
            keys=_oscillation(
                min(_limit(articulation, "head", YAW, 30.0) * .18, 5.0),
                cycles, YAW, 0.0,
            ),
            lag=style.chain_delay, label="head_stabilisation",
        ))

    chains = []
    if "tail" in regions:
        chains.append(ChainMotion(
            region="tail", side="center",
            amplitude_degrees=_limit(articulation, "tail", YAW, 20.0) * .45,
            frequency=float(cycles), phase_delay=style.chain_delay,
            damping=style.chain_damping * .4, axis=(0.0, 0.0, 1.0),
            segment_count=5, influence_falloff=.88,
        ))

    return MotionClipSpecification(
        clip_id="walk", subject_family=family,
        frame_start=frame_start, frame_end=frame_start + frame_count - 1,
        fps=fps, channels=tuple(channels), chains=tuple(chains),
        root=RootMotion(
            kind=RootMotionKind.FORWARD,
            distance=round(stride * cycles, 4),
            # More legs means less bob: a quadruped keeps its body far
            # steadier than a biped, and every bob lifts a planted foot.
            bob_amplitude=round(.06 * scale / max(1, len(hip_sides) / 2), 4),
            bob_cycles=float(cycles * 2),
            lateral_shift=round(.03 * scale / max(1, len(hip_sides) / 2), 4),
            interpolation=Interpolation.LINEAR,
        ),
        contacts=tuple(contacts), phases=_phases(style),
        secondary=_secondary(style, ("tail", "head", "elbow")),
        loop=True, style_id=style.style_id,
        description="Contact-aware walk driven from hips, knees and ankles.",
        notes=(
            "Stance and swing alternate; arms swing opposite the legs.",
            f"stride={stride} over {cycles} cycles.",
        ),
    )


def _gait_offset(side: str, sides: tuple[str, ...]) -> float:
    """Where this limb sits in the gait cycle, as a fraction."""
    lateral = .5 if side.endswith("right") else 0.0
    column = .25 if side.startswith("back") else 0.0
    return (lateral + column) % 1.0


def _gait_curve(amount, cycles, axis, phase):
    """A hip curve whose stance half is linear and whose swing half eases.

    A sinusoidal hip makes the foot's ground speed vary through the stance, so
    two feet planted at different points in their own cycles disagree about
    how fast the body is moving and one of them must slide. Driving the stance
    at constant angular rate is what lets a single root curve hold every
    planted foot still at once.
    """
    keys = []
    for cycle in range(cycles + 1):
        base = cycle + phase
        stance_start = (base + .25) / cycles
        stance_end = (base + .75) / cycles
        swing_end = (base + 1.25) / cycles
        # Stance: forward extreme to rear extreme at a constant rate.
        keys.append((stance_start, amount, Interpolation.EASE_IN_OUT))
        keys.append((stance_end, -amount, Interpolation.LINEAR))
        # Swing: the leg is unloaded, so it may accelerate and settle.
        keys.append((swing_end, amount, Interpolation.EASE_IN_OUT))

    inside = [key for key in keys if 0.0 <= key[0] <= 1.0]
    if not inside or inside[0][0] > 0.0:
        # Start from wherever the cycle already is at frame zero.
        first = inside[0] if inside else keys[0]
        previous = next(
            (key for key in reversed(keys) if key[0] < first[0]), None
        )
        if previous is not None and first[0] > previous[0]:
            blend = (0.0 - previous[0]) / (first[0] - previous[0])
            start = previous[1] + (first[1] - previous[1]) * blend
        else:
            start = first[1]
        inside.insert(0, (0.0, start, Interpolation.EASE_IN_OUT))
    if inside[-1][0] < 1.0:
        inside.append((1.0, inside[-1][1], Interpolation.LINEAR))
    return tuple(
        MotionKey(round(time, 6), _axis_value(axis, value), interpolation)
        for time, value, interpolation in inside
    )


def _oscillation(amount, cycles, axis, phase, unsigned=False):
    """Key a simple back-and-forth over the clip."""
    from math import pi, sin

    keys = []
    steps = max(4, int(cycles * 4))
    for step in range(steps + 1):
        time = step / steps
        wave = sin(2 * pi * (cycles * time - phase))
        value = abs(wave) if unsigned else wave
        keys.append(MotionKey(
            round(time, 6), _axis_value(axis, amount * value),
            Interpolation.EASE_IN_OUT,
        ))
    return tuple(keys)


def _limb_channel(region, side, amount, phase, cycles, axis, interpolation,
                  *, lag=0.0, unsigned=False):
    return MotionChannel(
        region=region, side=side, kind=ChannelKind.ROTATION,
        keys=_oscillation(amount, cycles, axis, phase, unsigned),
        lag=lag, label=f"{region}_{side}_gait",
    )


# --------------------------------------------------------------------------
# Reference-inspired body action
# --------------------------------------------------------------------------

def build_reference_action(
    articulation, *, style: MotionStyleSpecification = NEUTRAL_STYLE,
    fps: int = 24, frame_start: int = 1, frame_count: int = 120,
) -> MotionClipSpecification:
    """A body-led sweep in the reference's motion language.

    The organisation -- anticipate against the action, drive from the root and
    chest, let the head track, let the long chain continue after the body
    stops -- is taken from the reference analysis. No pose is copied.
    """
    regions = _regions(articulation)
    scale = _energy_scale(style)
    phases = _phases(style)
    anticipation_end = phases[0].end_time
    action_end = phases[1].end_time
    follow_end = phases[2].end_time
    channels: list[MotionChannel] = []

    def sweep(region, side, axis, amount, lag, back=.35):
        """Anticipate against, drive through, overshoot, then settle."""
        return MotionChannel(
            region=region, side=side, kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(anticipation_end,
                          _axis_value(axis, -amount * back),
                          Interpolation.EASE_IN_OUT),
                MotionKey(action_end, _axis_value(axis, amount),
                          Interpolation.EASE_IN),
                MotionKey(follow_end, _axis_value(axis, amount * .78),
                          Interpolation.EASE_OUT),
                MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
            ),
            lag=lag, label=f"{region}_{side}_sweep",
        )

    if "root" in regions:
        channels.append(sweep(
            "root", "center", YAW,
            _limit(articulation, "root", YAW, 45.0) * .8 * scale, 0.0,
        ))
    if "pelvis" in regions:
        channels.append(sweep(
            "pelvis", "center", YAW,
            _limit(articulation, "pelvis", YAW, 22.0) * .7 * scale,
            style.chain_delay * .25,
        ))
    if "chest" in regions:
        channels.append(sweep(
            "chest", "center", YAW,
            _limit(articulation, "chest", YAW, 22.0) * .85 * scale,
            style.chain_delay * .45,
        ))
    if "neck" in regions:
        channels.append(sweep(
            "neck", "center", YAW,
            _limit(articulation, "neck", YAW, 20.0) * .9 * scale,
            style.chain_delay * .7,
        ))
    if "head" in regions:
        # The head leads into the action then tracks through it.
        amount = _limit(articulation, "head", YAW, 30.0) * .9 * scale
        channels.append(MotionChannel(
            region="head", side="center", kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(anticipation_end * .6, _axis_value(YAW, -amount * .5),
                          Interpolation.EASE_OUT),
                MotionKey(action_end * .9, _axis_value(YAW, amount),
                          Interpolation.EASE_IN),
                MotionKey(follow_end, _axis_value(YAW, amount * .5),
                          Interpolation.EASE_OUT),
                MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
            ),
            lag=0.0, label="head_lead",
        ))

    # Front limbs adjust asynchronously rather than in unison.
    for index, side in enumerate(_sides(articulation, "hip")):
        channels.append(MotionChannel(
            region="hip", side=side, kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(anticipation_end,
                          _axis_value(PITCH, -6.0 * scale),
                          Interpolation.EASE_IN_OUT),
                MotionKey(action_end,
                          _axis_value(PITCH, 12.0 * scale * (1 if index % 2 else -1)),
                          Interpolation.EASE_IN),
                MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
            ),
            lag=style.chain_delay * (.2 + .12 * index), label=f"hip_{side}_adjust",
        ))

    chains = []
    if "tail" in regions:
        # The long chain is the point of this action: it keeps going well
        # after the body has stopped.
        chains.append(ChainMotion(
            region="tail", side="center",
            amplitude_degrees=_limit(articulation, "tail", YAW, 20.0) * .95,
            frequency=1.35, phase_delay=max(.12, style.chain_delay * 1.4),
            damping=style.chain_damping * .35, axis=(0.0, 0.0, 1.0),
            segment_count=5, influence_falloff=.94,
        ))
    if "neck" in regions:
        chains.append(ChainMotion(
            region="neck", side="center",
            amplitude_degrees=_limit(articulation, "neck", YAW, 20.0) * .5,
            frequency=1.1, phase_delay=style.chain_delay,
            damping=style.chain_damping * .5, axis=(0.0, 0.0, 1.0),
            segment_count=3, influence_falloff=.9,
        ))
    if "wing_root" in regions:
        for side in _sides(articulation, "wing_root"):
            mirror = 1.0 if side.endswith("left") else -1.0
            amount = _limit(articulation, "wing_root", ROLL, 58.0) * .55 * scale
            channels.append(MotionChannel(
                region="wing_root", side=side, kind=ChannelKind.ROTATION,
                keys=(
                    MotionKey(0.0, (0.0, 0.0, 0.0)),
                    MotionKey(anticipation_end,
                              _axis_value(ROLL, mirror * amount * .5),
                              Interpolation.EASE_IN_OUT),
                    MotionKey(action_end, _axis_value(ROLL, -mirror * amount),
                              Interpolation.EASE_IN),
                    MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
                ),
                lag=style.chain_delay * .5, label=f"wing_{side}_sweep",
            ))

    return MotionClipSpecification(
        clip_id="reference_action", subject_family="creature",
        frame_start=frame_start, frame_end=frame_start + frame_count - 1,
        fps=fps, channels=tuple(channels), chains=tuple(chains),
        root=RootMotion(
            kind=RootMotionKind.ARC_TURN, distance=.5, lateral_distance=.35,
            bob_amplitude=.05, bob_cycles=2.0,
            interpolation=Interpolation.EASE_IN_OUT,
        ),
        phases=phases,
        secondary=_secondary(style, ("tail", "neck", "head", "wing_tip")),
        style_id=style.style_id, camera_orbit_degrees=24.0,
        description="Reference-inspired body sweep with long-chain follow-through.",
        notes=(
            "Phase proportions and chain delay come from the reference style.",
            "Original motion: no reference pose is reproduced.",
        ),
    )


def build_idle(
    articulation, *, style: MotionStyleSpecification = NEUTRAL_STYLE,
    fps: int = 24, frame_start: int = 1, frame_count: int = 48,
) -> MotionClipSpecification:
    """Quiet breathing and drift, so a subject is never frozen."""
    regions = _regions(articulation)
    channels = []
    if "chest" in regions:
        channels.append(MotionChannel(
            region="chest", side="center", kind=ChannelKind.ROTATION,
            keys=_oscillation(2.4, 1, PITCH, 0.0),
            lag=0.0, label="breathing",
        ))
    if "head" in regions:
        channels.append(MotionChannel(
            region="head", side="center", kind=ChannelKind.ROTATION,
            keys=_oscillation(3.2, 1, YAW, .25),
            lag=style.chain_delay, label="head_drift",
        ))
    chains = []
    if "tail" in regions:
        chains.append(ChainMotion(
            region="tail", side="center", amplitude_degrees=5.5,
            frequency=1.0, phase_delay=style.chain_delay,
            damping=.15, axis=(0.0, 0.0, 1.0), segment_count=5,
            influence_falloff=.9,
        ))
    return MotionClipSpecification(
        clip_id="idle", subject_family="creature",
        frame_start=frame_start, frame_end=frame_start + frame_count - 1,
        fps=fps, channels=tuple(channels), chains=tuple(chains),
        root=RootMotion(bob_amplitude=.02, bob_cycles=1.0),
        phases=_phases(style), secondary=_secondary(style, ("tail",)),
        loop=True, style_id=style.style_id,
        description="Idle breathing with drifting head and tail.",
    )


# --------------------------------------------------------------------------
# Arm actions
# --------------------------------------------------------------------------

def build_arm_action(
    articulation, *, action: str = "wave",
    style: MotionStyleSpecification = NEUTRAL_STYLE, fps: int = 24,
    frame_start: int = 1, frame_count: int = 72, side: str | None = None,
) -> MotionClipSpecification:
    """Shoulder-driven arm actions: wave, point, reach, inspect, guard."""
    regions = _regions(articulation)
    if "shoulder" not in regions:
        raise ValueError("subject has no shoulder articulation")
    sides = _sides(articulation, "shoulder")
    acting = side or next((s for s in sides if s.endswith("right")), sides[0])
    scale = _energy_scale(style)
    phases = _phases(style)
    anticipation_end, action_end = phases[0].end_time, phases[1].end_time

    shoulder_limit = _limit(articulation, "shoulder", PITCH, 34.0)
    elbow_limit = _limit(articulation, "elbow", PITCH, 62.0)
    channels: list[MotionChannel] = []

    if action == "wave":
        lift = min(shoulder_limit * .85 * scale, 30.0)
        channels.append(MotionChannel(
            region="shoulder", side=acting, kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(anticipation_end, _axis_value(PITCH, -lift * .25),
                          Interpolation.EASE_IN_OUT),
                MotionKey(action_end * .8, _axis_value(PITCH, -lift),
                          Interpolation.EASE_OUT),
                MotionKey(.9, _axis_value(PITCH, -lift),
                          Interpolation.LINEAR),
                MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
            ),
            lag=0.0, label="wave_lift",
        ))
        # The wave itself lives in the elbow, once the arm is up.
        # Kept modest and unhurried: a faster wave crosses the angular
        # acceleration ceiling and reads as a twitch rather than a gesture.
        swing = min(elbow_limit * .3 * scale, 17.0)
        # Rounded once, so the anchor cannot end up a hair after the first
        # key generated from it.
        raised = round(action_end * .8, 6)
        keys = [
            MotionKey(0.0, (0.0, 0.0, 0.0)),
            MotionKey(raised, (0.0, 0.0, 0.0), Interpolation.EASE_IN_OUT),
        ]
        waves = 2
        for index in range(1, waves * 2 + 1):
            time = raised + (.92 - raised) * index / (waves * 2)
            direction = 1.0 if index % 2 else -1.0
            keys.append(MotionKey(
                round(min(.92, time), 6), _axis_value(PITCH, swing * direction),
                Interpolation.EASE_IN_OUT,
            ))
        keys.append(MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP))
        channels.append(MotionChannel(
            region="elbow", side=acting, kind=ChannelKind.ROTATION,
            keys=tuple(keys), lag=style.chain_delay * .3, label="wave_swing",
        ))
    elif action == "point":
        lift = min(shoulder_limit * .95 * scale, 32.0)
        channels.append(MotionChannel(
            region="shoulder", side=acting, kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(anticipation_end, _axis_value(PITCH, lift * .2),
                          Interpolation.EASE_IN_OUT),
                MotionKey(action_end, _axis_value(PITCH, -lift),
                          Interpolation.EASE_IN),
                MotionKey(.88, _axis_value(PITCH, -lift * .96),
                          Interpolation.EASE_OUT),
                MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
            ),
            lag=0.0, label="point_raise",
        ))
        # The elbow extends as the arm arrives: the point resolves outward.
        channels.append(MotionChannel(
            region="elbow", side=acting, kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(anticipation_end,
                          _axis_value(PITCH, min(elbow_limit * .5, 30.0)),
                          Interpolation.EASE_IN_OUT),
                MotionKey(action_end, (0.0, 0.0, 0.0), Interpolation.EASE_OUT),
                MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
            ),
            lag=style.chain_delay * .4, label="point_extend",
        ))
        if "head" in regions:
            channels.append(MotionChannel(
                region="head", side="center", kind=ChannelKind.ROTATION,
                keys=(
                    MotionKey(0.0, (0.0, 0.0, 0.0)),
                    MotionKey(action_end,
                              _axis_value(YAW,
                                          min(_limit(articulation, "head", YAW, 30.0) * .7,
                                              20.0) * (1 if acting.endswith("left") else -1)),
                              Interpolation.EASE_IN_OUT),
                    MotionKey(.9, _axis_value(YAW, 0.0), Interpolation.EASE_OUT),
                    MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
                ),
                lag=style.chain_delay * .2, label="point_look",
            ))
    else:
        raise ValueError(f"Unsupported arm action: {action}")

    # The opposite arm answers slightly, so the figure is not half-frozen.
    other = next((s for s in sides if s != acting), None)
    if other:
        channels.append(MotionChannel(
            region="shoulder", side=other, kind=ChannelKind.ROTATION,
            keys=(
                MotionKey(0.0, (0.0, 0.0, 0.0)),
                MotionKey(action_end, _axis_value(PITCH, 5.0 * scale),
                          Interpolation.EASE_IN_OUT),
                MotionKey(1.0, (0.0, 0.0, 0.0), Interpolation.SMOOTHERSTEP),
            ),
            lag=style.chain_delay * .6, label="counter_arm",
        ))

    return MotionClipSpecification(
        clip_id=action, subject_family="mechanical_figure",
        frame_start=frame_start, frame_end=frame_start + frame_count - 1,
        fps=fps, channels=tuple(channels), root=RootMotion(),
        phases=phases,
        # Mechanical settle: short, tight, no organic wobble.
        secondary=SecondaryMotionPolicy(
            lag_fraction=min(.5, style.chain_delay * .5),
            settle_cycles=1.0, damping=.7,
            overshoot=min(.05, style.overshoot * .3),
            applies_to=("elbow", "head"),
        ),
        style_id=style.style_id,
        description=f"Shoulder-and-elbow driven {action}.",
        notes=("Mechanical character retained: tight settle, low overshoot.",),
    )
