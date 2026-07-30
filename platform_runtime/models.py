from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobStatus(str, Enum):
    QUEUED = "queued"; PREPARING = "preparing"; PLANNING = "planning"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    EXECUTING = "executing"; RENDERING = "rendering"
    VISUAL_REVIEW = "visual_review"; REPAIRING = "repairing"
    EXPORTING = "exporting"; COMPLETED = "completed"
    ANIMATING = "animating"; RENDERING_VIDEO = "rendering_video"
    FAILED = "failed"; CANCELLED = "cancelled"


class JobStage(str, Enum):
    QUEUE = "queue"; PREPARATION = "preparation"; PLANNING = "planning"
    CONFIRMATION = "confirmation"; EXECUTION = "execution"
    RENDER = "render"; VISION = "vision"; REPAIR = "repair"
    EXPORT = "export"; COMPLETE = "complete"
    ANIMATION = "animation"; VIDEO_RENDER = "video_render"


class ArtifactType(str, Enum):
    BLEND_PROJECT = "blend_project"; GLB_MODEL = "glb_model"
    GLTF_MODEL = "gltf_model"; PNG_PREVIEW = "png_preview"
    PNG_THUMBNAIL = "png_thumbnail"; JSON_BLUEPRINT = "json_blueprint"
    JSON_PLAN = "json_plan"; JSON_CRITIQUE = "json_critique"
    JSON_QUALITY_REPORT = "json_quality_report"
    JSON_MANIFEST = "json_manifest"; MP4_TURNTABLE = "mp4_turntable"
    WEBM_TURNTABLE = "webm_turntable"; LOG_FILE = "log_file"
    MP4_ANIMATION = "mp4_animation"
    ANIMATION_METADATA = "animation_metadata"
    ANIMATION_PLAN = "animation_plan"
    VIDEO_THUMBNAIL = "video_thumbnail"
    MODEL_THUMBNAIL = "model_thumbnail"
    MODEL_METADATA = "model_metadata"
    GEOMETRY_SPECIFICATION = "geometry_specification"
    GEOMETRY_PLAN = "geometry_plan"
    GEOMETRY_QUALITY_REPORT = "geometry_quality_report"
    TOPOLOGY_REPORT = "topology_report"
    REFINEMENT_SPECIFICATION = "refinement_specification"
    REFINEMENT_EFFICIENCY = "refinement_efficiency"


@dataclass(frozen=True, slots=True)
class UserReference:
    user_id: str; display_name: str | None = None


@dataclass(slots=True)
class Project:
    project_id: str; name: str; description: str = ""
    owner_id: str | None = None; created_at: str = field(default_factory=now)
    updated_at: str = field(default_factory=now)
    active_revision_id: str | None = None
    revision_ids: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class GenerationSession:
    session_id: str; project_id: str
    created_at: str = field(default_factory=now)
    job_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class JobError:
    code: str; message: str; stage: JobStage
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class GenerationJob:
    job_id: str; project_id: str; session_id: str; prompt: str
    generation_domain: str = "auto"
    requested_outputs: list[str] = field(default_factory=lambda: ["png_preview"])
    quality_mode: str = "balanced"
    refinement_level: str = "refined"
    animation_preset: str = "turntable_360"
    animation_duration: float = 5.0
    animation_fps: int = 24
    video_quality: str = "medium"
    # Semantic articulated motion, selected by validated clip name.
    motion_mode: str = "auto"
    motion_clip: str = "auto"
    motion_style: str = "reference"
    parent_job_id: str | None = None
    parent_revision_id: str | None = None
    revision_id: str | None = None
    status: JobStatus = JobStatus.QUEUED; stage: JobStage = JobStage.QUEUE
    progress_percent: float = 0
    created_at: str = field(default_factory=now)
    started_at: str | None = None; completed_at: str | None = None
    cancelled_at: str | None = None; error: JobError | None = None
    worker_id: str | None = None
    artifact_ids: list[str] = field(default_factory=list)
    configuration_snapshot: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class JobProgress:
    job_id: str; status: JobStatus; stage: JobStage; progress_percent: float


@dataclass(frozen=True, slots=True)
class ProgressEvent:
    event_id: str; job_id: str; revision_id: str | None
    stage: JobStage; status: JobStatus; progress_percent: float
    message: str; timestamp: str = field(default_factory=now)
    metadata: dict[str, Any] = field(default_factory=dict)
    artifact_ids: tuple[str, ...] = ()
    error: JobError | None = None


@dataclass(frozen=True, slots=True)
class Artifact:
    artifact_id: str; project_id: str; revision_id: str
    job_id: str; type: ArtifactType; storage_key: str; mime_type: str
    size: int; sha256: str; created_at: str = field(default_factory=now)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ArtifactManifest:
    project_id: str; revision_id: str; job_id: str
    artifacts: tuple[Artifact, ...]; created_at: str
    generator_versions: dict[str, str]; model_versions: dict[str, str]
    blender_version: str; prompt_versions: dict[str, str]


@dataclass(frozen=True, slots=True)
class DesignRevision:
    revision_id: str; project_id: str; job_id: str; revision_number: int
    prompt: str; parent_revision_id: str | None = None
    intent_snapshot: dict[str, Any] = field(default_factory=dict)
    blueprint_snapshot: dict[str, Any] = field(default_factory=dict)
    plan_snapshot: dict[str, Any] = field(default_factory=dict)
    critique_snapshot: dict[str, Any] = field(default_factory=dict)
    repair_snapshot: dict[str, Any] = field(default_factory=dict)
    artifact_ids: tuple[str, ...] = ()
    quality_report: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=now)


@dataclass(frozen=True, slots=True)
class JobResult:
    job_id: str; project_id: str; revision_id: str
    status: JobStatus; artifacts: tuple[Artifact, ...]


@dataclass(frozen=True, slots=True)
class WorkerCapability:
    blender_version: str; supported_tools: tuple[str, ...]
    supported_domains: tuple[str, ...]; render_engines: tuple[str, ...]
    vision_available: bool; export_formats: tuple[str, ...]
    maximum_resolution: int; maximum_job_duration: float


@dataclass(frozen=True, slots=True)
class WorkerReference:
    worker_id: str; status: str; capabilities: WorkerCapability


@dataclass(slots=True)
class CancellationRequest:
    job_id: str; requested_at: str = field(default_factory=now)
    reason: str = ""; requested_by: str | None = None
    acknowledged: bool = False


@dataclass(frozen=True, slots=True)
class WorkerJobOutput:
    intent: dict[str, Any]; blueprint: dict[str, Any]; plan: dict[str, Any]
    quality_report: dict[str, Any]; preview_path: str
    critique: dict[str, Any] = field(default_factory=dict)
    model_path: str | None = None
    model_metadata: dict[str, Any] = field(default_factory=dict)
    geometry_specification: dict[str, Any] = field(default_factory=dict)
    geometry_plan: dict[str, Any] = field(default_factory=dict)
    geometry_quality_report: dict[str, Any] = field(default_factory=dict)
    topology_report: dict[str, Any] = field(default_factory=dict)
    animation_specification: dict[str, Any] = field(default_factory=dict)
    animation_plan: dict[str, Any] = field(default_factory=dict)
    animation_metadata: dict[str, Any] = field(default_factory=dict)
    video_path: str | None = None
    video_thumbnail_path: str | None = None
    refinement_specification: dict[str, Any] = field(default_factory=dict)
    refinement_efficiency: dict[str, Any] = field(default_factory=dict)
