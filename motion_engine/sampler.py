"""Evaluate a semantic clip into baked per-object transforms.

Channel keys are semantic and sparse; this samples them per frame, applies
chain phase-delay and attenuation, adds secondary follow-through, runs forward
kinematics, and bakes the result into the location/rotation each owned object
needs. Deterministic: the same clip always produces the same numbers.
"""

from __future__ import annotations

from .easing import damped_settle, ease, sine_wave
from .kinematics import (
    IDENTITY, JointHierarchy, decompose, multiply, rotation_about,
    transform_point,
)
from .models import (
    BakedMotion, ChannelKind, Interpolation, MotionChannel,
    MotionClipSpecification, ObjectTransformTrack, RootMotionKind, Vector3,
)


def _sample_channel(channel: MotionChannel, time: float) -> Vector3:
    """Value of one channel at a normalised clip time, with its lag applied."""
    shifted = time - channel.lag
    keys = channel.keys
    if shifted <= keys[0].time:
        return keys[0].value
    if shifted >= keys[-1].time:
        return keys[-1].value
    for earlier, later in zip(keys, keys[1:]):
        if earlier.time <= shifted <= later.time:
            span = later.time - earlier.time
            raw = 0.0 if span <= 0 else (shifted - earlier.time) / span
            # The *incoming* key owns the easing into it, so a phase can be
            # authored as "arrive here, fast".
            blend = ease(later.interpolation, raw)
            return tuple(  # type: ignore[return-value]
                earlier.value[axis]
                + (later.value[axis] - earlier.value[axis]) * blend
                for axis in range(3)
            )
    return keys[-1].value


def _chain_pose(chain, segment_index: int, time: float) -> Vector3:
    """One chain segment's rotation: delayed and attenuated down the chain.

    ``phase = base_phase - i * phase_delay`` and
    ``amplitude = base_amplitude * falloff**i`` -- the segment nearest the body
    leads, the tip trails and moves less, which is what reads as a chain
    rather than a rigid rod.
    """
    phase = segment_index * chain.phase_delay
    amplitude = chain.amplitude_degrees * (chain.influence_falloff ** segment_index)
    # Damping bleeds the oscillation away over the clip rather than letting it
    # ring at full strength to the last frame.
    decay = 1.0 - chain.damping * min(1.0, time)
    wave = sine_wave(time, cycles=chain.frequency, phase=phase)
    magnitude = amplitude * wave * max(0.0, decay) * chain.direction
    return tuple(axis * magnitude for axis in chain.axis)  # type: ignore[return-value]


def _root_offset(clip: MotionClipSpecification, time: float) -> Vector3:
    """Whole-subject travel plus bob and lateral weight shift."""
    root = clip.root
    progress = ease(root.interpolation, time)
    forward = lateral = 0.0
    if root.sampled_forward:
        # A measured curve always wins over the analytic ramp.
        last = len(root.sampled_forward) - 1
        position = time * last
        low = int(position)
        high = min(low + 1, last)
        blend = position - low
        forward = (
            root.sampled_forward[low] * (1 - blend)
            + root.sampled_forward[high] * blend
        )
        bob = root.bob_amplitude * abs(sine_wave(time, cycles=root.bob_cycles))
        shift = root.lateral_shift * sine_wave(time, cycles=root.bob_cycles / 2)
        return (forward, shift, bob + root.vertical_offset)
    if root.kind is RootMotionKind.FORWARD:
        forward = root.distance * progress
    elif root.kind is RootMotionKind.BACKWARD:
        forward = -root.distance * progress
    elif root.kind is RootMotionKind.LATERAL:
        lateral = root.lateral_distance * progress
    elif root.kind is RootMotionKind.ARC_TURN:
        forward = root.distance * progress
        lateral = root.lateral_distance * progress
    elif root.kind is RootMotionKind.HOVER:
        forward = root.distance * progress

    # The pelvis rises twice per stride: once per planted foot.
    bob = root.bob_amplitude * abs(sine_wave(time, cycles=root.bob_cycles))
    shift = root.lateral_shift * sine_wave(time, cycles=root.bob_cycles / 2)
    return (forward, lateral + shift, bob)


def _secondary_offset(clip, region: str, time: float) -> float:
    """Follow-through: a decaying wobble trailing the primary motion."""
    policy = clip.secondary
    if policy is None or (policy.applies_to and region not in policy.applies_to):
        return 0.0
    delayed = time - policy.lag_fraction
    if delayed <= 0:
        return 0.0
    return policy.overshoot * damped_settle(
        min(1.0, delayed), cycles=policy.settle_cycles, damping=policy.damping,
    )


def build_pose(
    clip: MotionClipSpecification, hierarchy: JointHierarchy, time: float,
) -> dict[str, Vector3]:
    """Every joint's euler rotation at one normalised clip time."""
    pose: dict[str, list[float]] = {}

    def accumulate(joint_id: str, value: Vector3) -> None:
        current = pose.setdefault(joint_id, [0.0, 0.0, 0.0])
        for axis in range(3):
            current[axis] += value[axis]

    for channel in clip.channels:
        if channel.kind is not ChannelKind.ROTATION:
            continue
        joint_id = channel.joint_id
        if joint_id not in hierarchy.joints:
            continue
        accumulate(joint_id, _sample_channel(channel, time))

    # Chain motion is deliberately *not* applied here. A chain region is one
    # joint owning many ordered members, and each member needs its own delay
    # and attenuation, so it is applied per member during baking instead.

    result: dict[str, Vector3] = {}
    for joint_id, value in pose.items():
        joint = hierarchy.joints[joint_id]
        wobble = _secondary_offset(clip, joint.region, time)
        if wobble:
            value = [component * (1.0 + wobble) for component in value]
        # Secondary motion embellishes; it never buys extra range. The bound
        # is the joint's limit or whatever the channel already asked for,
        # whichever is larger -- so follow-through cannot push a joint past
        # its limit, while an authored channel that is already over-limit
        # stays over-limit and is reported by validation rather than hidden.
        limits = joint.rotation_limits_degrees
        base = pose[joint_id]
        result[joint_id] = tuple(  # type: ignore[assignment]
            max(-bound, min(bound, value[axis]))
            for axis, bound in enumerate(
                max(limits[axis], abs(base[axis])) for axis in range(3)
            )
        )
    return result


def _resolve_driver(hierarchy, component_id, component_parents, root_joint):
    """Which joint moves this component.

    A part that no joint lists still has to travel with the body: a spaceship
    wing rides the hull, a horn rides the head. Walking up the component
    parentage finds the nearest articulated ancestor, and the root catches
    anything left over. Without this only the single root member moved and the
    rest of the subject stayed behind.
    """
    direct = hierarchy.object_joint.get(component_id)
    if direct is not None:
        return direct
    current, guard = component_parents.get(component_id), 0
    while current is not None and guard < 32:
        inherited = hierarchy.object_joint.get(current)
        if inherited is not None:
            return inherited
        current = component_parents.get(current)
        guard += 1
    return root_joint


def bake_clip(
    clip: MotionClipSpecification, articulation, *,
    object_names: dict[str, str],
    member_locations: dict[str, Vector3] | None = None,
    component_parents: dict[str, str | None] | None = None,
    pose_overrides: dict[int, dict[str, Vector3]] | None = None,
) -> BakedMotion:
    """Sample a clip every frame and bake world transforms per object.

    ``object_names`` maps a semantic component id to its owned Blender object
    name. Components without a mapping are simply not animated.
    ``member_locations`` supplies each component's world position so a chain
    can pivot segment-by-segment instead of rotating as one board.
    """
    hierarchy = JointHierarchy(articulation)
    frames = list(range(clip.frame_start, clip.frame_end + 1))
    span = max(1, len(frames) - 1)
    locations = member_locations or {}
    parents = component_parents or {}
    root_joint = next(
        (
            joint_id for joint_id, joint in hierarchy.joints.items()
            if hierarchy.parents.get(joint_id) is None
        ),
        None,
    )
    drivers = {
        component_id: _resolve_driver(
            hierarchy, component_id, parents, root_joint
        )
        for component_id in object_names
    }

    # A chain region owns several ordered members -- tail_segment_1..n. Each
    # gets its own pivot, taken from the previous segment's position, so
    # rotations accumulate down the chain the way a real tail bends.
    chain_members: dict[str, list[tuple[str, int, Vector3]]] = {}
    for chain in clip.chains:
        for joint in hierarchy.joints.values():
            if joint.region != chain.region:
                continue
            if chain.side not in ("any", joint.side):
                continue
            ordered: list[tuple[str, int, Vector3]] = []
            previous_pivot = tuple(float(v) for v in joint.pivot)
            for index, member in enumerate(sorted(joint.member_ids)):
                ordered.append((member, index, previous_pivot))
                previous_pivot = tuple(
                    float(v) for v in locations.get(member, previous_pivot)
                )
            chain_members[f"{chain.region}:{joint.side}"] = ordered

    per_object_frames: dict[str, list[tuple[int, Vector3, Vector3]]] = {}
    object_positions: dict[str, list[Vector3]] = {}
    joint_series: dict[str, list[Vector3]] = {}
    contact_series: dict[str, list[Vector3]] = {}
    root_series: list[Vector3] = []

    for position, frame in enumerate(frames):
        time = position / span
        pose = build_pose(clip, hierarchy, time)
        # Solved joints replace the authored ones for that frame. The foot
        # lock produces these, so contact wins over the authored swing while
        # every other joint keeps the style's motion.
        if pose_overrides:
            solved = pose_overrides.get(frame)
            if solved:
                pose = {**pose, **solved}
        offset = _root_offset(clip, time)
        root_series.append(offset)
        world = hierarchy.evaluate(pose, offset)

        for joint_id in hierarchy.joints:
            joint_series.setdefault(joint_id, []).append(
                pose.get(joint_id, (0.0, 0.0, 0.0))
            )

        # Per-member matrices, including the extra chain rotation that varies
        # along the chain rather than per joint.
        for component_id, name in object_names.items():
            joint_id = drivers.get(component_id)
            matrix = world.get(joint_id) if joint_id else None
            if matrix is None:
                continue
            chain_matrix = _chain_matrix(
                clip, hierarchy, chain_members, component_id, joint_id, time
            )
            if chain_matrix is not None:
                matrix = multiply(matrix, chain_matrix)
            location, rotation = decompose(matrix)
            per_object_frames.setdefault(name, []).append(
                (frame, location, rotation)
            )
            # Where the part itself ends up, which is what continuity and
            # ground checks must look at.
            rest = locations.get(component_id)
            if rest is not None:
                object_positions.setdefault(name, []).append(
                    transform_point(matrix, tuple(float(v) for v in rest))
                )

        for contact in clip.contacts:
            joint = _joint_for(hierarchy, contact.region, contact.side)
            if joint is None:
                continue
            matrix = world.get(joint.joint_id)
            if matrix is None:
                continue
            contact_series.setdefault(contact.label, []).append(
                transform_point(matrix, joint.pivot)
            )

    tracks = tuple(
        ObjectTransformTrack(
            object_name=name,
            frames=tuple(entry[0] for entry in entries),
            locations=tuple(entry[1] for entry in entries),
            rotations_degrees=tuple(entry[2] for entry in entries),
            interpolation=Interpolation.LINEAR,
        )
        for name, entries in sorted(per_object_frames.items())
    )
    return BakedMotion(
        clip_id=clip.clip_id, frame_start=clip.frame_start,
        frame_end=clip.frame_end, fps=clip.fps, tracks=tracks,
        joint_series={
            joint_id: tuple(values) for joint_id, values in joint_series.items()
        },
        object_positions={
            name: tuple(values) for name, values in object_positions.items()
        },
        contact_series={
            label: tuple(values) for label, values in contact_series.items()
        },
        root_series=tuple(root_series),
    )


def _joint_for(hierarchy: JointHierarchy, region: str, side: str):
    for joint in hierarchy.joints.values():
        if joint.region == region and joint.side == side:
            return joint
    return None


def _chain_matrix(clip, hierarchy, chain_members, component_id, joint_id, time):
    """Accumulated chain transform for one member.

    Segment ``i`` inherits every rotation before it, each about its own pivot,
    so the chain bends progressively instead of swinging rigidly. Combined
    with the per-segment phase delay and falloff this is what makes a tail
    read as a tail.
    """
    joint = hierarchy.joints.get(joint_id)
    if joint is None:
        return None
    for chain in clip.chains:
        if chain.region != joint.region:
            continue
        if chain.side not in ("any", joint.side):
            continue
        ordered = chain_members.get(f"{chain.region}:{joint.side}", [])
        index = next(
            (i for member, i, _ in ordered if member == component_id), None
        )
        if index is None:
            continue
        accumulated = IDENTITY
        for _, segment_index, pivot in ordered[:index + 1]:
            accumulated = multiply(accumulated, rotation_about(
                pivot, _chain_pose(chain, segment_index, time)
            ))
        return accumulated
    return None
