from __future__ import annotations

from .models import GenerationJob, JobStage, JobStatus, now

_NEXT = {
    JobStatus.QUEUED: {JobStatus.PREPARING},
    JobStatus.PREPARING: {JobStatus.PLANNING},
    JobStatus.PLANNING: {JobStatus.AWAITING_CONFIRMATION},
    JobStatus.AWAITING_CONFIRMATION: {JobStatus.EXECUTING},
    JobStatus.EXECUTING: {JobStatus.ANIMATING, JobStatus.RENDERING},
    JobStatus.ANIMATING: {JobStatus.RENDERING_VIDEO},
    JobStatus.RENDERING_VIDEO: {JobStatus.RENDERING},
    JobStatus.RENDERING: {JobStatus.VISUAL_REVIEW},
    JobStatus.VISUAL_REVIEW: {JobStatus.REPAIRING, JobStatus.EXPORTING},
    JobStatus.REPAIRING: {JobStatus.RENDERING},
    JobStatus.EXPORTING: {JobStatus.COMPLETED},
}
_STAGE = {
    JobStatus.QUEUED: JobStage.QUEUE,
    JobStatus.PREPARING: JobStage.PREPARATION,
    JobStatus.PLANNING: JobStage.PLANNING,
    JobStatus.AWAITING_CONFIRMATION: JobStage.CONFIRMATION,
    JobStatus.EXECUTING: JobStage.EXECUTION,
    JobStatus.RENDERING: JobStage.RENDER,
    JobStatus.VISUAL_REVIEW: JobStage.VISION,
    JobStatus.REPAIRING: JobStage.REPAIR,
    JobStatus.ANIMATING: JobStage.ANIMATION,
    JobStatus.RENDERING_VIDEO: JobStage.VIDEO_RENDER,
    JobStatus.EXPORTING: JobStage.EXPORT,
    JobStatus.COMPLETED: JobStage.COMPLETE,
    JobStatus.FAILED: JobStage.COMPLETE,
    JobStatus.CANCELLED: JobStage.COMPLETE,
}


def transition(job: GenerationJob, target: JobStatus, progress: float) -> None:
    if target in {JobStatus.FAILED, JobStatus.CANCELLED}:
        if job.status in {JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED}:
            raise ValueError(f"Cannot transition terminal job {job.status.value}")
    elif target not in _NEXT.get(job.status, set()):
        raise ValueError(f"Invalid job transition {job.status.value}->{target.value}")
    if progress < job.progress_percent or not 0 <= progress <= 100:
        raise ValueError("Job progress must be monotonic and between 0 and 100")
    job.status, job.stage, job.progress_percent = target, _STAGE[target], progress
    if job.started_at is None and target != JobStatus.QUEUED:
        job.started_at = now()
    if target == JobStatus.COMPLETED:
        job.completed_at = now()
    if target == JobStatus.CANCELLED:
        job.cancelled_at = now()
