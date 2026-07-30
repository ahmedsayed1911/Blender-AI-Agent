"""Semantic motion models.

Motion is described against the *semantic articulation regions* produced in
Milestone 16 Gate A -- ``left_hip``, ``wing_tip_left``, ``tail`` -- never
against Blender objects, data paths or F-curves. A clip is a bounded,
declarative structure; compiling it into keyframes is a separate, validated
step.

Pure Python: no bpy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

Vector3 = tuple[float, float, float]

# Absolute ceilings. No clip, style or preset may exceed these.
MAX_CLIP_FRAMES = 240
# Ceiling for a single articulated joint. Per-joint limits from the
# articulation map are stricter still and are enforced during validation.
MAX_JOINT_DEGREES = 90.0
# Ceiling for one channel's authored value. Whole-body presentation motion --
# a blade's half-turn reveal -- legitimately exceeds any single joint's range.
MAX_CHANNEL_DEGREES = 180.0
MAX_ROOT_TRANSLATION = 12.0
MAX_CHAIN_SEGMENTS = 12
MAX_KEYS_PER_CHANNEL = 64


class Interpolation(str, Enum):
    """Allowlisted easing policies. No Bezier handle editing is exposed."""

    LINEAR = "linear"
    EASE_IN = "ease_in"
    EASE_OUT = "ease_out"
    EASE_IN_OUT = "ease_in_out"
    SMOOTHSTEP = "smoothstep"
    SMOOTHERSTEP = "smootherstep"
    # Bounded overshoot, only for secondary motion.
    OVERSHOOT = "overshoot"
    STEP = "step"


class PhaseKind(str, Enum):
    NEUTRAL = "neutral"
    ANTICIPATION = "anticipation"
    ACTION = "action"
    PEAK = "peak"
    FOLLOW_THROUGH = "follow_through"
    RECOVERY = "recovery"
    SETTLE = "settle"


class ChannelKind(str, Enum):
    ROTATION = "rotation"
    TRANSLATION = "translation"


@dataclass(frozen=True, slots=True)
class MotionKey:
    """One semantic key: a value reached at a normalised clip time."""

    time: float                     # 0..1 across the clip
    value: Vector3                  # degrees for rotation, metres for translation
    interpolation: Interpolation = Interpolation.EASE_IN_OUT

    def __post_init__(self) -> None:
        if not 0.0 <= self.time <= 1.0:
            raise ValueError("motion key time must be within 0..1")
        if len(self.value) != 3:
            raise ValueError("motion key value must be a 3-vector")


@dataclass(frozen=True, slots=True)
class MotionChannel:
    """A driven semantic region and its keys."""

    region: str
    side: str
    kind: ChannelKind
    keys: tuple[MotionKey, ...]
    # Fraction of the clip this channel lags behind its driver. This is what
    # makes motion propagate rather than snap in unison.
    lag: float = 0.0
    label: str = ""

    def __post_init__(self) -> None:
        if not self.keys:
            raise ValueError(f"channel {self.region}/{self.side} has no keys")
        if len(self.keys) > MAX_KEYS_PER_CHANNEL:
            raise ValueError("channel exceeds the key ceiling")
        if not 0.0 <= self.lag <= .5:
            raise ValueError("channel lag must be within 0..0.5")
        times = [key.time for key in self.keys]
        if times != sorted(times):
            raise ValueError("channel keys must be ordered in time")
        limit = (
            MAX_CHANNEL_DEGREES if self.kind is ChannelKind.ROTATION
            else MAX_ROOT_TRANSLATION
        )
        for key in self.keys:
            if any(abs(component) > limit for component in key.value):
                raise ValueError(
                    f"channel {self.region}/{self.side} exceeds its bound"
                )

    @property
    def joint_id(self) -> str:
        return f"{self.region}_{self.side}"


@dataclass(frozen=True, slots=True)
class ChainMotion:
    """Delayed, attenuated motion along a segmented chain.

    Reusable for a tail, a neck, wing fingers, a tentacle, or a segmented
    mechanical appendage. Deterministic: no simulation.
    """

    region: str
    side: str = "center"
    amplitude_degrees: float = 12.0
    frequency: float = 1.0
    phase_delay: float = .12          # per segment, as a fraction of a cycle
    damping: float = .35              # attenuation per segment, 0..1
    axis: Vector3 = (0.0, 0.0, 1.0)
    segment_count: int = 5
    influence_falloff: float = .85    # amplitude multiplier per segment
    direction: float = 1.0

    def __post_init__(self) -> None:
        if not 1 <= self.segment_count <= MAX_CHAIN_SEGMENTS:
            raise ValueError("chain segment count out of range")
        if not 0 <= self.amplitude_degrees <= MAX_JOINT_DEGREES:
            raise ValueError("chain amplitude out of range")
        if not 0 <= self.phase_delay <= .5:
            raise ValueError("chain phase delay out of range")
        if not 0 <= self.damping <= 1:
            raise ValueError("chain damping out of range")
        if not 0 < self.influence_falloff <= 1.2:
            raise ValueError("chain falloff out of range")
        if not .05 <= self.frequency <= 8.0:
            raise ValueError("chain frequency out of range")


class RootMotionKind(str, Enum):
    STATIONARY = "stationary"
    FORWARD = "forward"
    BACKWARD = "backward"
    LATERAL = "lateral"
    ARC_TURN = "arc_turn"
    HOVER = "hover"


@dataclass(frozen=True, slots=True)
class RootMotion:
    """Bounded whole-subject travel, coordinated with planted contact."""

    kind: RootMotionKind = RootMotionKind.STATIONARY
    distance: float = 0.0
    lateral_distance: float = 0.0
    turn_degrees: float = 0.0
    # Vertical bob applied over the cycle, and how many bobs per cycle.
    bob_amplitude: float = 0.0
    bob_cycles: float = 2.0
    lateral_shift: float = 0.0
    interpolation: Interpolation = Interpolation.EASE_IN_OUT
    # Per-frame forward offsets extracted from the planted foot. A constant
    # forward velocity cannot cancel a sinusoidal foot path, so a walk whose
    # root ramps linearly always slides; this curve is measured from the
    # animation itself and is what keeps contact honest.
    sampled_forward: tuple[float, ...] = ()
    # Constant vertical settle. A subject standing at full leg extension has
    # no slack for a stride: the foot cannot move forward or back without
    # leaving the leg's reach. Dropping the body a little buys that slack,
    # which is what a real walk does.
    vertical_offset: float = 0.0

    def __post_init__(self) -> None:
        if abs(self.vertical_offset) > 1.0:
            raise ValueError("root vertical_offset exceeds its bound")
        if self.sampled_forward and any(
            abs(value) > MAX_ROOT_TRANSLATION for value in self.sampled_forward
        ):
            raise ValueError("sampled root motion exceeds its bound")
        for name, value, limit in (
            ("distance", self.distance, MAX_ROOT_TRANSLATION),
            ("lateral_distance", self.lateral_distance, MAX_ROOT_TRANSLATION),
            ("bob_amplitude", self.bob_amplitude, 1.0),
            ("lateral_shift", self.lateral_shift, 1.0),
        ):
            if abs(value) > limit:
                raise ValueError(f"root {name} exceeds its bound")
        if abs(self.turn_degrees) > 180.0:
            raise ValueError("root turn exceeds its bound")


@dataclass(frozen=True, slots=True)
class ContactEvent:
    """A semantic contact: which limb is planted, when, and how firmly."""

    label: str                       # left_foot_contact, front_left_contact...
    region: str
    side: str
    start_time: float                # normalised clip time
    end_time: float
    ground_height: float = 0.0
    position_tolerance: float = .06
    height_tolerance: float = .04

    def __post_init__(self) -> None:
        if not 0.0 <= self.start_time < self.end_time <= 1.0:
            raise ValueError(f"contact {self.label} has an invalid interval")


@dataclass(frozen=True, slots=True)
class MotionPhase:
    kind: PhaseKind
    start_time: float
    end_time: float
    interpolation: Interpolation = Interpolation.EASE_IN_OUT

    def __post_init__(self) -> None:
        if not 0.0 <= self.start_time <= self.end_time <= 1.0:
            raise ValueError(f"phase {self.kind} has an invalid interval")


@dataclass(frozen=True, slots=True)
class SecondaryMotionPolicy:
    """Deterministic follow-through applied on top of primary motion."""

    lag_fraction: float = .08
    settle_cycles: float = 1.5
    damping: float = .45
    overshoot: float = .06
    applies_to: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not 0 <= self.lag_fraction <= .5:
            raise ValueError("secondary lag out of range")
        if not 0 <= self.overshoot <= .35:
            raise ValueError("secondary overshoot out of range")


@dataclass(frozen=True, slots=True)
class MotionClipSpecification:
    """A complete, bounded, semantic motion clip."""

    clip_id: str
    subject_family: str
    frame_start: int
    frame_end: int
    fps: int
    channels: tuple[MotionChannel, ...] = ()
    chains: tuple[ChainMotion, ...] = ()
    root: RootMotion = field(default_factory=RootMotion)
    contacts: tuple[ContactEvent, ...] = ()
    phases: tuple[MotionPhase, ...] = ()
    secondary: SecondaryMotionPolicy | None = None
    loop: bool = False
    style_id: str = "authored"
    camera_orbit_degrees: float = 0.0
    description: str = ""
    notes: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.frame_end <= self.frame_start:
            raise ValueError("clip frame_end must exceed frame_start")
        if self.frame_count > MAX_CLIP_FRAMES:
            raise ValueError(
                f"clip exceeds the {MAX_CLIP_FRAMES}-frame ceiling"
            )
        if not 12 <= self.fps <= 60:
            raise ValueError("clip fps outside the safe range")

    @property
    def frame_count(self) -> int:
        return self.frame_end - self.frame_start + 1

    @property
    def duration_seconds(self) -> float:
        return round(self.frame_count / self.fps, 4)

    @property
    def driven_regions(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(
            [channel.region for channel in self.channels]
            + [chain.region for chain in self.chains]
        ))


@dataclass(frozen=True, slots=True)
class ObjectTransformTrack:
    """Baked world transform keys for one owned object."""

    object_name: str
    frames: tuple[int, ...]
    locations: tuple[Vector3, ...]
    rotations_degrees: tuple[Vector3, ...]
    interpolation: Interpolation = Interpolation.LINEAR

    def __post_init__(self) -> None:
        if not (len(self.frames) == len(self.locations)
                == len(self.rotations_degrees)):
            raise ValueError("transform track lengths must match")
        if not self.frames:
            raise ValueError("transform track has no frames")


@dataclass(frozen=True, slots=True)
class BakedMotion:
    """Everything needed to key a clip, plus what it will be checked against."""

    clip_id: str
    frame_start: int
    frame_end: int
    fps: int
    tracks: tuple[ObjectTransformTrack, ...]
    # joint_id -> per-frame euler degrees, retained for validation.
    joint_series: dict[str, tuple[Vector3, ...]] = field(default_factory=dict)
    # object name -> per-frame world position of that part. The object origin
    # is not this: these meshes bake world-space vertices with an identity
    # transform, so a part staged far from the origin has a large origin
    # offset that says nothing about how far the geometry actually moved.
    object_positions: dict[str, tuple[Vector3, ...]] = field(default_factory=dict)
    # contact label -> per-frame world position of the contact member.
    contact_series: dict[str, tuple[Vector3, ...]] = field(default_factory=dict)
    root_series: tuple[Vector3, ...] = field(default_factory=tuple)

    @property
    def key_count(self) -> int:
        return sum(len(track.frames) * 6 for track in self.tracks)


@dataclass(frozen=True, slots=True)
class SmoothnessMetric:
    joint_id: str
    peak_angular_velocity: float      # degrees per frame
    peak_angular_acceleration: float
    peak_jerk: float
    spike_count: int
    reversal_count: int


@dataclass(frozen=True, slots=True)
class ContactMetric:
    label: str
    planted_frames: int
    max_slide: float
    mean_slide: float
    max_ground_error: float
    within_tolerance: bool


@dataclass(frozen=True, slots=True)
class MotionValidationReport:
    valid: bool
    clip_id: str
    frame_count: int
    driven_objects: int
    joint_limit_violations: tuple[str, ...] = ()
    invalid_parent_chains: tuple[str, ...] = ()
    discontinuities: tuple[str, ...] = ()
    ground_penetrations: tuple[str, ...] = ()
    floating_contacts: tuple[str, ...] = ()
    excessive_velocity: tuple[str, ...] = ()
    excessive_acceleration: tuple[str, ...] = ()
    wing_asymmetry: float = 0.0
    chain_continuity_ok: bool = True
    contact_metrics: tuple[ContactMetric, ...] = ()
    smoothness: tuple[SmoothnessMetric, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def error_count(self) -> int:
        return sum(len(group) for group in (
            self.joint_limit_violations, self.invalid_parent_chains,
            self.discontinuities, self.ground_penetrations,
            self.floating_contacts, self.excessive_velocity,
            self.excessive_acceleration,
        ))
