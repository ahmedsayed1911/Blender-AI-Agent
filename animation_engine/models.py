"""Canonical Blender-independent animation and video models."""
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class AnimationPresetName(str, Enum):
    TURNTABLE_360 = "turntable_360"
    CAMERA_ORBIT = "camera_orbit"
    PRODUCT_REVEAL = "product_reveal"
    CREATURE_IDLE = "creature_idle"


@dataclass(frozen=True, slots=True)
class AnimationIntent:
    preset: AnimationPresetName
    domain: str
    duration_seconds: float
    fps: int
    resolution: tuple[int, int]


@dataclass(frozen=True, slots=True)
class AnimationPreset:
    name: AnimationPresetName
    version: str
    supported_domains: tuple[str, ...]
    supported_target_types: tuple[str, ...]
    required_tools: tuple[str, ...]
    minimum_duration: float
    maximum_duration: float
    default_fps: int
    default_frame_count: int
    camera_behavior: str
    lighting_behavior: str
    limitations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AnimationTarget:
    object_name: str
    component_id: str
    semantic_role: str


@dataclass(frozen=True, slots=True)
class KeyframeDefinition:
    frame: int
    channel: str
    value: tuple[float, ...]
    interpolation: str


@dataclass(frozen=True, slots=True)
class OrbitDefinition:
    camera_name: str
    subject_names: tuple[str, ...]
    azimuth_start: float
    azimuth_end: float
    elevation: float
    radius: float | None
    interpolation: str


@dataclass(frozen=True, slots=True)
class TurntableDefinition:
    subject_names: tuple[str, ...]
    pivot: tuple[float, float, float]
    clockwise: bool
    angle_degrees: float = 360.0


@dataclass(frozen=True, slots=True)
class IdleMotionDefinition:
    torso_names: tuple[str, ...]
    head_names: tuple[str, ...]
    tail_names: tuple[str, ...]
    vertical_amplitude: float
    head_degrees: float
    tail_degrees: float
    jaw_degrees: float


@dataclass(frozen=True, slots=True)
class AnimationSpecification:
    specification_id: str
    plan_id: str
    job_id: str
    revision_id: str
    intent: AnimationIntent
    targets: tuple[AnimationTarget, ...]
    camera_name: str
    turntable: TurntableDefinition | None = None
    orbit: OrbitDefinition | None = None
    idle: IdleMotionDefinition | None = None


@dataclass(frozen=True, slots=True)
class AnimationOperation:
    operation_id: str
    tool_name: str
    arguments: dict[str, Any]


@dataclass(frozen=True, slots=True)
class AnimationPlan:
    plan_id: str
    preset: AnimationPresetName
    frame_start: int
    frame_end: int
    fps: int
    operations: tuple[AnimationOperation, ...]


@dataclass(frozen=True, slots=True)
class AnimationValidationResult:
    valid: bool
    errors: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AnimationCreationResult:
    preset: str
    frame_start: int
    frame_end: int
    fps: int
    target_names: tuple[str, ...]
    action_names: tuple[str, ...]
    keyframe_count: int
    loop_compatible: bool


@dataclass(frozen=True, slots=True)
class VideoRenderResult:
    success: bool
    output_path: str
    thumbnail_path: str
    width: int
    height: int
    fps: int
    frame_count: int
    duration_seconds: float
    file_size: int
    sha256: str
    mime_type: str
    codec: str
    container: str
    first_last_motion_expected: bool
    errors: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AnimationQualityReport:
    valid: bool
    preset: str
    loop_compatible: bool
    expected_motion: bool
    target_count: int
    frame_count: int
    warnings: tuple[str, ...] = ()
