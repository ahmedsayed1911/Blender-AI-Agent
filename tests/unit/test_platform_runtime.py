import asyncio
from dataclasses import asdict
import json
from pathlib import Path
import shutil
from uuid import uuid4

import pytest

from core.config import RuntimeConfig
from platform_runtime import (
    ArtifactType, AutoApproveConfirmationProvider, GenerationJob,
    CompositeProgressSink, InMemoryConfirmationProvider,
    InMemoryProgressSink, JobRunner,
    JobStatus, LocalArtifactStore, PlatformRepositories, Project,
    WorkerCapability, WorkerJobOutput, WorkerReference, new_id, transition,
)


class FakeWorker:
    worker_id = "fake-worker"
    current_job_id = None

    def __init__(self, preview):
        self.preview = preview
        self.calls = 0

    async def start_job(self, job, cancellation):
        cancellation.check()
        self.calls += 1
        return WorkerJobOutput(
            {"domain": "test"}, {"nodes": []},
            {"plan_id": "safe", "steps": []}, {"score": 100},
            str(self.preview),
        )

    async def cancel_job(self, job_id): return False

    async def health(self):
        return WorkerReference("fake-worker", "available", WorkerCapability(
            "test", ("scene_info",), ("test",), ("EEVEE",), True,
            ("png",), 512, 60,
        ))


def test_state_machine_and_invalid_transition():
    job = GenerationJob("job", "project", "session", "prompt")
    transition(job, JobStatus.PREPARING, 5)
    transition(job, JobStatus.PLANNING, 10)
    with pytest.raises(ValueError, match="Invalid"):
        transition(job, JobStatus.COMPLETED, 100)
    with pytest.raises(ValueError, match="monotonic"):
        transition(job, JobStatus.AWAITING_CONFIRMATION, 2)


def test_confirmation_providers():
    async def exercise():
        yes = AutoApproveConfirmationProvider()
        assert await yes.confirm("job", "summary")
        no = InMemoryConfirmationProvider(False)
        assert not await no.confirm("job", "summary")
        assert no.requests == [("job", "summary")]
    asyncio.run(exercise())


def test_artifact_safety_hash_and_public_key():
    root = Path("artifacts") / f"baa-platform-artifacts-{uuid4().hex}"
    store = LocalArtifactStore(root)
    try:
        artifact = store.put_bytes(
            project_id="prj_test", revision_id="rev_test", job_id="job_test",
            artifact_type=ArtifactType.PNG_PREVIEW,
            relative_name="preview.png", data=b"png", mime_type="image/png",
        )
        assert artifact.sha256
        assert not Path(artifact.storage_key).is_absolute()
        assert artifact.storage_key.startswith("projects/")
        with pytest.raises(ValueError):
            store.put_bytes(
                project_id="prj_test", revision_id="rev_test",
                job_id="job_test", artifact_type=ArtifactType.PNG_PREVIEW,
                relative_name="../escape.png", data=b"x",
                mime_type="image/png",
            )
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_repository_persistence_and_complete_mock_job():
    base = Path("artifacts") / f"baa-platform-test-{uuid4().hex}"
    base.mkdir(parents=True, exist_ok=True)
    db = base / "platform.db"
    db.unlink(missing_ok=True)
    preview = base / "preview.png"
    preview.write_bytes(b"\x89PNG\r\n\x1a\nmock")
    try:
        repos = PlatformRepositories(db)
        sink = InMemoryProgressSink()
        project = Project("prj_mock", "Mock")
        job = GenerationJob("job_mock", project.project_id, "ses_mock", "prompt")

        async def review(_path, _prompt):
            return {"overall_score": 80}

        runner = JobRunner(
            repos, LocalArtifactStore(base / "artifacts"),
            FakeWorker(preview), AutoApproveConfirmationProvider(), sink,
            RuntimeConfig(), vision_reviewer=review,
        )
        result = asyncio.run(runner.run(project, job))
        assert result.status is JobStatus.COMPLETED
        assert repos.jobs.get(job.job_id).status is JobStatus.COMPLETED
        assert len(repos.revisions.list()) == 1
        assert all(
            not Path(artifact.storage_key).is_absolute()
            for artifact in result.artifacts
        )
        percents = [event.progress_percent for event in sink.events]
        assert percents == sorted(percents)
        assert sink.events[-1].message == "job_completed"
        public = json.dumps(
            asdict(result), default=lambda value: value.value
        )
        assert "C:\\\\" not in public and "C:/" not in public
    finally:
        shutil.rmtree(base, ignore_errors=True)


def test_confirmation_decline_persists_cancellation():
    base = Path("artifacts") / f"baa-platform-cancel-{uuid4().hex}"
    base.mkdir(parents=True)
    preview = base / "preview.png"; preview.write_bytes(b"png")
    repos = PlatformRepositories(base / "platform.db")
    job = GenerationJob("job_cancel", "prj_cancel", "ses", "prompt")
    runner = JobRunner(
        repos, LocalArtifactStore(base / "artifacts"), FakeWorker(preview),
        InMemoryConfirmationProvider(False), InMemoryProgressSink(),
        RuntimeConfig(), vision_reviewer=lambda *_: None,
    )
    try:
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(runner.run(Project("prj_cancel", "Cancel"), job))
        assert repos.jobs.get(job.job_id).status is JobStatus.CANCELLED
    finally:
        shutil.rmtree(base, ignore_errors=True)


def test_event_sink_failure_does_not_corrupt_other_sink():
    class Broken:
        def emit(self, _event): raise RuntimeError("sink unavailable")
    memory = InMemoryProgressSink()
    sink = CompositeProgressSink(Broken(), memory)
    job = GenerationJob("job", "project", "session", "prompt")
    transition(job, JobStatus.PREPARING, 5)
    from platform_runtime import ProgressEvent, JobStage
    event = ProgressEvent(
        "event", job.job_id, None, job.stage, job.status, 5, "ok"
    )
    sink.emit(event)
    assert memory.events == [event]


def test_png_only_job_does_not_register_glb():
    assert GenerationJob(
        "job", "project", "session", "prompt"
    ).requested_outputs == ["png_preview"]
