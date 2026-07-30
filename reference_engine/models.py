"""Reference-video analysis models.

These describe what was *measured* from a reference clip and the reusable
motion style derived from it. Nothing here is motion capture: no skeleton is
solved, no joint angles are recovered, and no pose is tracked. The measurements
are frame-level image statistics -- subject occupancy, silhouette change,
centroid drift, cut detection -- from which a coarse phase structure and a
style profile are inferred.

Pure Python: no bpy, no OpenCV. The extractor supplies the numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class MotionPhaseKind(str, Enum):
    """Phases of an action, in the order they normally occur."""

    NEUTRAL = "neutral"
    ANTICIPATION = "anticipation"
    ACTION = "action"
    PEAK = "peak"
    FOLLOW_THROUGH = "follow_through"
    RECOVERY = "recovery"
    SETTLE = "settle"


@dataclass(frozen=True, slots=True)
class SampledFrame:
    """One measured frame. All values are image statistics, not poses."""

    index: int
    timestamp: float
    # Fraction of the frame occupied by the subject (foreground estimate).
    occupancy: float
    # Normalised centroid of that foreground, in 0..1 frame coordinates.
    centroid_x: float
    centroid_y: float
    # Bounding box of the foreground, normalised.
    extent_x: float
    extent_y: float
    # Mean absolute difference against the previous sampled frame, 0..1.
    frame_delta: float
    # Change in the foreground mask itself, 0..1: silhouette movement rather
    # than lighting or colour change.
    silhouette_delta: float
    # Mean edge density, a coarse proxy for detail/scene complexity.
    edge_density: float
    mean_luminance: float


@dataclass(frozen=True, slots=True)
class ShotBoundary:
    index: int
    timestamp: float
    strength: float


@dataclass(frozen=True, slots=True)
class MotionPhaseWindow:
    kind: MotionPhaseKind
    start_time: float
    end_time: float
    peak_time: float
    mean_activity: float
    peak_activity: float

    @property
    def duration(self) -> float:
        return round(self.end_time - self.start_time, 4)


@dataclass(frozen=True, slots=True)
class ReferenceMotionAnalysis:
    """Everything measured from one reference clip."""

    source_name: str
    duration_seconds: float
    fps: float
    width: int
    height: int
    frame_count: int
    sample_count: int
    sample_interval: float
    active_start: float
    active_end: float
    shot_count: int
    shot_boundaries: tuple[ShotBoundary, ...]
    phases: tuple[MotionPhaseWindow, ...]
    mean_occupancy: float
    peak_occupancy: float
    mean_silhouette_delta: float
    peak_silhouette_delta: float
    silhouette_change_index: float
    # Total normalised travel of the subject centroid across the active
    # section, and its largest single-interval step.
    root_travel: float
    peak_root_speed: float
    direction_changes: int
    # Positive when the clip accelerates into its action, negative when it
    # front-loads and decays.
    acceleration_bias: float
    camera_motion_index: float
    activity_series: tuple[float, ...] = field(default_factory=tuple)
    samples: tuple[SampledFrame, ...] = field(default_factory=tuple)
    notes: tuple[str, ...] = field(default_factory=tuple)
    limitations: tuple[str, ...] = (
        "Frame-statistics analysis only: no skeleton, no pose tracking, "
        "no motion capture.",
        "Phase boundaries are inferred from activity envelopes, not from "
        "annotated key poses.",
    )

    @property
    def active_duration(self) -> float:
        return round(self.active_end - self.active_start, 4)


class StyleLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True, slots=True)
class MotionStyleSpecification:
    """A reusable style profile, not a copy of the reference.

    Fractions describe how a clip's duration is spent; they are applied to any
    subject and any clip length, which is what keeps the reference from being
    baked into individual objects.
    """

    style_id: str
    energy: StyleLevel
    anticipation_fraction: float
    action_fraction: float
    follow_through_fraction: float
    settle_fraction: float
    # Per-segment delay through a chain, as a fraction of the action window.
    chain_delay: float
    chain_damping: float
    # 0.5 is linear; above that the action accelerates into its peak.
    acceleration_bias: float
    silhouette_change_target: float
    overshoot: float
    camera_pacing: StyleLevel
    source: str = "authored"
    notes: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        total = (
            self.anticipation_fraction + self.action_fraction
            + self.follow_through_fraction + self.settle_fraction
        )
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"style fractions must sum to 1.0, got {total}")
        for name, value in (
            ("chain_delay", self.chain_delay),
            ("chain_damping", self.chain_damping),
            ("acceleration_bias", self.acceleration_bias),
            ("silhouette_change_target", self.silhouette_change_target),
        ):
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        if not 0.0 <= self.overshoot <= 0.35:
            raise ValueError("overshoot must be between 0 and 0.35")

    def window(self, kind: MotionPhaseKind) -> float:
        return {
            MotionPhaseKind.ANTICIPATION: self.anticipation_fraction,
            MotionPhaseKind.ACTION: self.action_fraction,
            MotionPhaseKind.FOLLOW_THROUGH: self.follow_through_fraction,
            MotionPhaseKind.SETTLE: self.settle_fraction,
        }.get(kind, 0.0)


# A neutral fallback used when no reference has been analysed.
NEUTRAL_STYLE = MotionStyleSpecification(
    style_id="neutral",
    energy=StyleLevel.MEDIUM,
    anticipation_fraction=.15,
    action_fraction=.4,
    follow_through_fraction=.25,
    settle_fraction=.2,
    chain_delay=.12,
    chain_damping=.35,
    acceleration_bias=.5,
    silhouette_change_target=.4,
    overshoot=.06,
    camera_pacing=StyleLevel.MEDIUM,
    source="authored",
    notes=("Used when no reference clip has been analysed.",),
)
