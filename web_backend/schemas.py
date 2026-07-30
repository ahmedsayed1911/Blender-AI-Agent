from __future__ import annotations

from typing import Any
from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateProjectRequest(StrictModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=2000)
    owner_id: str | None = Field(default=None, max_length=128)
    metadata: dict[str, Any] = {}


class UpdateProjectRequest(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=2000)
    metadata: dict[str, Any] | None = None


class CreateJobRequest(StrictModel):
    project_id: str
    prompt: str = Field(min_length=1, max_length=8000)
    generation_domain: str = "auto"
    requested_outputs: list[str] = ["png_preview"]
    quality_mode: str = Field(default="balanced", pattern="^(fast|balanced|quality)$")
    # draft/standard/high are the user-facing refinement levels; the legacy
    # blockout/refined/presentation names stay accepted for compatibility.
    refinement_level: str = Field(
        default="standard",
        pattern="^(draft|standard|high|presentation|blockout|refined)$",
    )
    animation_preset: str = Field(
        default="turntable_360",
        pattern="^(turntable_360|camera_orbit|product_reveal|creature_idle)$",
    )
    animation_duration: float = Field(default=5, ge=3, le=8)
    animation_fps: int = Field(default=24, ge=12, le=60)
    video_quality: str = Field(default="medium", pattern="^(draft|medium|high)$")
    # Semantic articulated motion. These select a validated clip by name from
    # the motion catalogue; no animation payload, data path or curve can be
    # supplied by a client.
    motion_mode: str = Field(
        default="auto", pattern="^(auto|idle|walk|action|fly|cinematic)$",
    )
    motion_clip: str = Field(default="auto", max_length=40)
    motion_style: str = Field(default="reference", pattern="^(reference|neutral)$")
    auto_confirm: bool = False
    parent_revision_id: str | None = None
    metadata: dict[str, Any] = {}

    @field_validator("requested_outputs")
    @classmethod
    def outputs(cls, value):
        allowed = {"png_preview", "glb_model", "json_metadata",
                   "mp4_turntable", "mp4_animation", "animation_metadata",
                   "motion_metadata"}
        if not value or len(value) != len(set(value)) or not set(value) <= allowed:
            raise ValueError("requested_outputs contains unsupported values")
        return value

    @field_validator("motion_clip")
    @classmethod
    def motion_clip_is_known(cls, value):
        from motion_engine.catalog import CLIP_NAMES

        if value != "auto" and value not in CLIP_NAMES:
            raise ValueError(
                f"motion_clip must be 'auto' or one of {sorted(CLIP_NAMES)}"
            )
        return value


class ConfirmJobRequest(StrictModel):
    approved: bool
    comment: str = Field(default="", max_length=1000)


class CancelJobRequest(StrictModel):
    reason: str = Field(default="", max_length=1000)


class CreateRevisionRequest(StrictModel):
    project_id: str; prompt: str; parent_revision_id: str | None = None


class ProjectResponse(BaseModel):
    project_id: str; owner_id: str | None; name: str; description: str
    created_at: str; updated_at: str; active_revision_id: str | None
    revision_ids: list[str]; metadata: dict[str, Any]


class JobResponse(BaseModel):
    job_id: str; project_id: str; session_id: str; revision_id: str | None
    prompt: str; generation_domain: str; requested_outputs: list[str]
    quality_mode: str; refinement_level: str
    animation_preset: str; animation_duration: float
    animation_fps: int; video_quality: str
    motion_mode: str = "auto"; motion_clip: str = "auto"
    motion_style: str = "reference"
    status: str; stage: str; progress_percent: float
    created_at: str; started_at: str | None; completed_at: str | None
    cancelled_at: str | None; worker_id: str | None; artifact_ids: list[str]
    error: dict[str, Any] | None


class RevisionResponse(BaseModel):
    revision_id: str; project_id: str; job_id: str
    parent_revision_id: str | None; revision_number: int; prompt: str
    artifact_ids: list[str]; quality_report: dict[str, Any]; created_at: str


class ArtifactResponse(BaseModel):
    artifact_id: str; project_id: str; revision_id: str; job_id: str
    type: str; mime_type: str; size: int; sha256: str; created_at: str
    download_url: str; preview_url: str | None = None


class WorkerResponse(BaseModel):
    worker_id: str; status: str; capabilities: dict[str, Any]


class HealthResponse(BaseModel):
    status: str; api: str; database: str; artifact_store: str
    scheduler: str; blender_worker: str; ollama: str
    planner_model: str; vision_model: str


class ErrorResponse(BaseModel):
    code: str; message: str; request_id: str; details: dict[str, Any] = {}


class PaginatedResponse(BaseModel):
    items: list[Any]; limit: int; offset: int; total: int
