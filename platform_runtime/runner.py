from __future__ import annotations

import asyncio
from dataclasses import asdict
from pathlib import Path

from core.config import RuntimeConfig
from core.serialization import to_json_compatible
from vision_engine import VisionClient

from .artifacts import LocalArtifactStore
from .confirmation import IConfirmationProvider
from .events import IProgressEventSink
from .models import (
    ArtifactType, CancellationRequest, DesignRevision, GenerationJob,
    JobError, JobResult, JobStage, JobStatus, ProgressEvent, Project,
    new_id, now,
)
from .repositories import PlatformRepositories
from .state import transition
from .workers import CancellationToken, IBlenderWorker


def configuration_snapshot(config: RuntimeConfig) -> dict:
    return {
        "planner_model": config.ollama_model,
        "critic_model": config.vision_critic_model or config.vision_model,
        "comparator_model": config.vision_comparator_model or config.vision_model,
        "quality_mode": config.vision_quality_mode,
        "timeouts": {
            "generation": config.generation_timeout,
            "vision_fast": config.vision_fast_timeout,
            "vision_quality": config.vision_quality_timeout,
        },
        "limits": {
            "steps": config.max_plan_steps,
            "objects": config.max_generated_objects,
            "iterations": config.vision_max_iterations,
        },
        "render": {
            "engine": config.render_engine,
            "maximum_width": config.render_max_width,
            "maximum_height": config.render_max_height,
        },
        "enabled_generation_domains": config.enabled_generation_domains,
    }


class JobRunner:
    def __init__(
        self, repositories: PlatformRepositories, artifacts: LocalArtifactStore,
        worker: IBlenderWorker, confirmation: IConfirmationProvider,
        events: IProgressEventSink, config: RuntimeConfig | None = None,
        vision_reviewer=None,
    ):
        self.repositories, self.artifacts = repositories, artifacts
        self.worker, self.confirmation, self.events = worker, confirmation, events
        self.config = config or RuntimeConfig.from_env()
        self.vision_reviewer = vision_reviewer
        self.cancellations: dict[str, CancellationToken] = {}

    def _emit(self, job, message, metadata=None):
        event = ProgressEvent(
            new_id("evt"), job.job_id, job.revision_id, job.stage,
            job.status, job.progress_percent, message,
            metadata=metadata or {}, artifact_ids=tuple(job.artifact_ids),
            error=job.error,
        )
        self.repositories.events.save(event)
        self.events.emit(event)

    def _move(self, job, status, progress, message):
        transition(job, status, progress)
        self.repositories.jobs.save(job)
        self._emit(job, message)

    async def run(self, project: Project, job: GenerationJob) -> JobResult:
        token = self.cancellations.setdefault(job.job_id, CancellationToken())
        job.configuration_snapshot = configuration_snapshot(self.config)
        job.worker_id = self.worker.worker_id
        self.repositories.projects.save(project)
        self.repositories.jobs.save(job)
        try:
            token.check()
            self._move(job, JobStatus.PREPARING, 5, "job_preparing")
            token.check()
            self._move(job, JobStatus.PLANNING, 15, "planning_started")
            self._move(
                job, JobStatus.AWAITING_CONFIRMATION, 25,
                "confirmation_required",
            )
            approved = await self.confirmation.confirm(
                job.job_id,
                f"Generate '{job.prompt}' through confirmed MCP Tools?",
            )
            if not approved:
                token.cancel("Confirmation declined")
                token.check()
            token.check()
            self._move(job, JobStatus.EXECUTING, 35, "execution_started")
            self._emit(job, "geometry_execution_started", {
                "refinement_level": job.refinement_level,
            })
            if hasattr(self.worker, "progress_callback"):
                def worker_progress(message, metadata):
                    if message == "animation_execution_started":
                        self._move(job, JobStatus.ANIMATING, 60, message)
                    elif message == "frame_render_started":
                        self._move(job, JobStatus.RENDERING_VIDEO, 65, message)
                    else:
                        self._emit(job, message, metadata)
                self.worker.progress_callback = worker_progress
            output = await self.worker.start_job(job, token)
            self._emit(job, "geometry_specification_created", {
                "specification_id": output.geometry_specification.get(
                    "specification_id"
                ),
            })
            self._emit(job, "geometry_plan_validated", {
                "operation_count": len(
                    output.geometry_plan.get("operations", ())
                ),
            })
            for operation in output.geometry_plan.get("operations", ()):
                self._emit(job, "geometry_component_completed", {
                    "component_id": operation.get("component_id"),
                    "semantic_role": operation.get("semantic_role"),
                })
            self._emit(job, "geometry_refinement_started", {
                "level": output.geometry_plan.get("refinement_level"),
            })
            self._emit(job, "topology_validation_completed",
                       output.topology_report)
            self._emit(job, "geometry_validation_completed", {
                "score": output.geometry_quality_report.get("score"),
                "warnings": output.topology_report.get("warnings", ()),
            })
            if output.animation_plan:
                if job.status == JobStatus.EXECUTING:
                    # Test/fallback workers may not expose live progress.
                    self._move(job, JobStatus.ANIMATING, 60,
                               "animation_execution_started")
                    self._move(job, JobStatus.RENDERING_VIDEO, 65,
                               "frame_render_started")
            self._move(job, JobStatus.RENDERING, 70, "render_completed")
            token.check()
            self._move(job, JobStatus.VISUAL_REVIEW, 78, "visual_review_ready")
            token.check()
            critic_model = self.config.vision_critic_model \
                or self.config.vision_model
            if self.vision_reviewer is not None:
                critique = to_json_compatible(await self.vision_reviewer(
                    output.preview_path, job.prompt
                ))
                duration = 0.0
            else:
                critic = VisionClient(
                    self.config.ollama_base_url, critic_model,
                    self.config.vision_fast_timeout,
                    connect_timeout=self.config.vision_connect_timeout,
                    total_timeout=self.config.vision_fast_timeout + 30,
                    max_queue_wait=self.config.vision_max_queue_wait,
                )
                critique = to_json_compatible(await critic.critique(
                    output.preview_path, job.prompt,
                    {"job_id": job.job_id, "mode": "read_only"},
                ))
                duration = critic.last_inference_duration
            self._emit(job, "vision_critique_completed", {
                "model": critic_model,
                "duration": duration,
            })
            revision = DesignRevision(
                job.revision_id or new_id("rev"), project.project_id, job.job_id,
                len(project.revision_ids)+1, job.prompt,
                job.parent_revision_id or project.active_revision_id,
                output.intent, output.blueprint,
                output.plan, critique, {}, (),
                output.quality_report,
            )
            job.revision_id = revision.revision_id
            artifacts = [
                self.artifacts.put_json(
                    output.blueprint, project_id=project.project_id,
                    revision_id=revision.revision_id, job_id=job.job_id,
                    artifact_type=ArtifactType.JSON_BLUEPRINT,
                    relative_name="blueprint.json",
                ),
                self.artifacts.put_json(
                    output.plan, project_id=project.project_id,
                    revision_id=revision.revision_id, job_id=job.job_id,
                    artifact_type=ArtifactType.JSON_PLAN,
                    relative_name="plan.json",
                ),
                self.artifacts.put_json(
                    output.quality_report, project_id=project.project_id,
                    revision_id=revision.revision_id, job_id=job.job_id,
                    artifact_type=ArtifactType.JSON_QUALITY_REPORT,
                    relative_name="quality-report.json",
                ),
                self.artifacts.put_file(
                    output.preview_path, project_id=project.project_id,
                    revision_id=revision.revision_id, job_id=job.job_id,
                    artifact_type=ArtifactType.PNG_PREVIEW,
                    relative_name="preview.png", mime_type="image/png",
                ),
            ]
            for payload, artifact_type, relative_name in (
                (output.geometry_specification,
                 ArtifactType.GEOMETRY_SPECIFICATION,
                 "geometry-specification.json"),
                (output.geometry_plan, ArtifactType.GEOMETRY_PLAN,
                 "geometry-plan.json"),
                (output.geometry_quality_report,
                 ArtifactType.GEOMETRY_QUALITY_REPORT,
                 "geometry-quality-report.json"),
                (output.topology_report, ArtifactType.TOPOLOGY_REPORT,
                 "topology-report.json"),
                (output.refinement_specification,
                 ArtifactType.REFINEMENT_SPECIFICATION,
                 "refinement-specification.json"),
                (output.refinement_efficiency,
                 ArtifactType.REFINEMENT_EFFICIENCY,
                 "refinement-efficiency.json"),
            ):
                if payload:
                    artifacts.append(self.artifacts.put_json(
                        payload, project_id=project.project_id,
                        revision_id=revision.revision_id, job_id=job.job_id,
                        artifact_type=artifact_type, relative_name=relative_name,
                    ))
            if critique:
                artifacts.append(self.artifacts.put_json(
                    critique, project_id=project.project_id,
                    revision_id=revision.revision_id, job_id=job.job_id,
                    artifact_type=ArtifactType.JSON_CRITIQUE,
                    relative_name="critique.json",
                ))
            if output.model_path:
                self._emit(job, "model_export_started")
                artifacts.append(self.artifacts.put_file(
                    output.model_path, project_id=project.project_id,
                    revision_id=revision.revision_id, job_id=job.job_id,
                    artifact_type=ArtifactType.GLB_MODEL,
                    relative_name="model.glb",
                    mime_type="model/gltf-binary",
                ))
                artifacts.append(self.artifacts.put_json(
                    output.model_metadata, project_id=project.project_id,
                    revision_id=revision.revision_id, job_id=job.job_id,
                    artifact_type=ArtifactType.MODEL_METADATA,
                    relative_name="model-metadata.json",
                ))
                self._emit(job, "model_export_completed")
                self._emit(job, "model_validation_completed")
            if output.video_path:
                animation_type = (
                    ArtifactType.MP4_TURNTABLE
                    if job.animation_preset in {
                        "turntable_360", "camera_orbit", "product_reveal"
                    } else ArtifactType.MP4_ANIMATION
                )
                artifacts.extend((
                    self.artifacts.put_file(
                        output.video_path, project_id=project.project_id,
                        revision_id=revision.revision_id, job_id=job.job_id,
                        artifact_type=animation_type,
                        relative_name="animation.mp4", mime_type="video/mp4",
                    ),
                    self.artifacts.put_file(
                        output.video_thumbnail_path,
                        project_id=project.project_id,
                        revision_id=revision.revision_id, job_id=job.job_id,
                        artifact_type=ArtifactType.VIDEO_THUMBNAIL,
                        relative_name="animation-thumbnail.png",
                        mime_type="image/png",
                    ),
                    self.artifacts.put_json(
                        output.animation_plan, project_id=project.project_id,
                        revision_id=revision.revision_id, job_id=job.job_id,
                        artifact_type=ArtifactType.ANIMATION_PLAN,
                        relative_name="animation-plan.json",
                    ),
                    self.artifacts.put_json(
                        output.animation_metadata,
                        project_id=project.project_id,
                        revision_id=revision.revision_id, job_id=job.job_id,
                        artifact_type=ArtifactType.ANIMATION_METADATA,
                        relative_name="animation-metadata.json",
                    ),
                ))
                self._emit(job, "video_artifact_registered")
            token.check()
            self._move(job, JobStatus.EXPORTING, 90, "artifacts_registering")
            manifest, manifest_artifact = self.artifacts.manifest(
                project_id=project.project_id,
                revision_id=revision.revision_id, job_id=job.job_id,
                artifacts=artifacts, versions={
                    "generators": {"platform_runtime": "1.0"},
                    "models": {
                        "planner": self.config.ollama_model,
                        "critic": self.config.vision_critic_model
                                  or self.config.vision_model,
                    },
                    "blender": "worker-runtime",
                    "prompts": {"generation": "generation-intent-v1"},
                },
            )
            artifacts.append(manifest_artifact)
            for artifact in artifacts:
                self.repositories.artifacts.save(artifact)
                self._emit(job, "artifact_registered", {
                    "artifact_id": artifact.artifact_id,
                    "type": artifact.type.value,
                })
            job.artifact_ids = [item.artifact_id for item in artifacts]
            revision = DesignRevision(
                revision.revision_id, revision.project_id, revision.job_id,
                revision.revision_number, revision.prompt,
                revision.parent_revision_id, revision.intent_snapshot,
                revision.blueprint_snapshot, revision.plan_snapshot,
                revision.critique_snapshot, revision.repair_snapshot,
                tuple(job.artifact_ids), revision.quality_report,
                revision.created_at,
            )
            self.repositories.revisions.save(revision)
            project.revision_ids.append(revision.revision_id)
            project.active_revision_id = revision.revision_id
            project.updated_at = now()
            self.repositories.projects.save(project)
            self._move(job, JobStatus.COMPLETED, 100, "job_completed")
            return JobResult(
                job.job_id, project.project_id, revision.revision_id,
                job.status, tuple(artifacts),
            )
        except asyncio.CancelledError as exc:
            transition(job, JobStatus.CANCELLED, job.progress_percent)
            job.error = JobError(
                "JOB_CANCELLED", str(exc), job.stage,
                {"rollback_needed": job.status == JobStatus.EXECUTING},
            )
            self.repositories.jobs.save(job); self._emit(job, "job_cancelled")
            raise
        except Exception as exc:
            previous = job.stage
            transition(job, JobStatus.FAILED, job.progress_percent)
            job.error = JobError(
                type(exc).__name__, str(exc), previous
            )
            self.repositories.jobs.save(job); self._emit(job, "job_failed")
            raise

    async def cancel(self, request: CancellationRequest) -> bool:
        token = self.cancellations.get(request.job_id)
        if token is None:
            return False
        token.cancel(request.reason)
        request.acknowledged = True
        await self.worker.cancel_job(request.job_id)
        return True
