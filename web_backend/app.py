from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import asdict
import json
import time
from uuid import uuid4

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse, Response

from core.config import RuntimeConfig
from platform_runtime import (
    ArtifactType, CompositeProgressSink, GenerationJob, JobRunner,
    JobStage, JobStatus, JsonLinesProgressSink, LocalArtifactStore,
    LocalBlenderWorker, PlatformRepositories, ProgressEvent, Project,
    new_id,
)
from .schemas import *
from .services import (
    AutoOrDeferredConfirmation, DeferredConfirmationProvider,
    LocalJobScheduler,
)


def _project(value): return ProjectResponse(**asdict(value))


def _job(value):
    raw = asdict(value)
    raw["status"], raw["stage"] = value.status.value, value.stage.value
    if value.error:
        raw["error"]["stage"] = value.error.stage.value
    allowed = JobResponse.model_fields
    return JobResponse(**{key: raw[key] for key in allowed})


def _revision(value):
    raw = asdict(value); raw["artifact_ids"] = list(value.artifact_ids)
    allowed = RevisionResponse.model_fields
    return RevisionResponse(**{key: raw[key] for key in allowed})


def _artifact(value):
    preview = (
        f"/api/v1/artifacts/{value.artifact_id}/download"
        if value.type in {ArtifactType.PNG_PREVIEW, ArtifactType.PNG_THUMBNAIL,
                          ArtifactType.VIDEO_THUMBNAIL}
        else None
    )
    return ArtifactResponse(
        artifact_id=value.artifact_id, project_id=value.project_id,
        revision_id=value.revision_id, job_id=value.job_id,
        type=value.type.value, mime_type=value.mime_type, size=value.size,
        sha256=value.sha256, created_at=value.created_at,
        download_url=f"/api/v1/artifacts/{value.artifact_id}/download",
        preview_url=preview,
    )


def _page(values, limit, offset):
    selected = values[offset:offset+limit]
    return PaginatedResponse(
        items=selected, limit=limit, offset=offset, total=len(values)
    )


def create_app(
    repositories=None, artifact_store=None, worker=None, config=None,
    vision_reviewer=None,
) -> FastAPI:
    config = config or RuntimeConfig.from_env()
    repos = repositories or PlatformRepositories()
    artifacts = artifact_store or LocalArtifactStore()
    worker = worker or LocalBlenderWorker(config)
    deferred = DeferredConfirmationProvider()
    confirmations = AutoOrDeferredConfirmation(deferred)
    sink = JsonLinesProgressSink("artifacts/platform/api-events.jsonl")
    runner = JobRunner(
        repos, artifacts, worker, confirmations, sink, config,
        vision_reviewer=vision_reviewer,
    )
    scheduler = LocalJobScheduler(runner, repos)

    @asynccontextmanager
    async def lifespan(app):
        await scheduler.start()
        yield
        await scheduler.shutdown()

    app = FastAPI(
        title="Blender AI Agent API", version="1.0.0", lifespan=lifespan,
        description="Local safe job API. Blender mutations execute only through MCP.",
    )
    app.state.repositories, app.state.artifacts = repos, artifacts
    app.state.worker, app.state.scheduler = worker, scheduler
    app.state.confirmations, app.state.config = confirmations, config
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000", "http://127.0.0.1:3000",
            "http://localhost:5173", "http://127.0.0.1:5173",
            "http://localhost:5174", "http://127.0.0.1:5174",
        ],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "Last-Event-ID", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid4().hex
        request.state.request_id = request_id
        started = time.monotonic()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time"] = f"{time.monotonic()-started:.6f}"
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        detail = exc.detail if isinstance(exc.detail, dict) else {
            "code": "VALIDATION_ERROR", "message": str(exc.detail)
        }
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                code=detail.get("code", "VALIDATION_ERROR"),
                message=detail.get("message", "Request failed"),
                request_id=request.state.request_id,
                details=detail.get("details", {}),
            ).model_dump(),
        )

    @app.exception_handler(Exception)
    async def internal_error(request, _exc):
        return JSONResponse(status_code=500, content=ErrorResponse(
            code="INTERNAL_ERROR", message="Internal server error",
            request_id=getattr(request.state, "request_id", "unknown"),
        ).model_dump())

    def require(repo, identifier, code):
        value = repo.get(identifier)
        if value is None:
            raise HTTPException(404, {"code": code, "message": "Resource not found"})
        return value

    @app.get("/health", response_model=HealthResponse, summary="API health")
    async def health():
        worker_health = await worker.health()
        ollama = "unavailable"
        planner = vision = "unavailable"
        try:
            async with httpx.AsyncClient(
                base_url=config.ollama_base_url, timeout=5
            ) as client:
                models = {
                    item["name"] for item in
                    (await client.get("/api/tags")).json()["models"]
                }
            ollama = "available"
            planner = "available" if config.ollama_model in models else "missing"
            critic = config.vision_critic_model or config.vision_model
            vision = "available" if critic in models else "missing"
        except Exception:
            pass
        status = "ok" if worker_health.status == "available" \
            and ollama == "available" else "degraded"
        return HealthResponse(
            status=status, api="available", database="available",
            artifact_store="available", scheduler="available"
            if scheduler.running else "stopped",
            blender_worker=worker_health.status, ollama=ollama,
            planner_model=planner, vision_model=vision,
        )

    @app.get("/api/v1/motion/catalog", summary="Available semantic motion")
    async def motion_catalog():
        """Which clips exist and which families can perform them.

        Lets a client offer only motion the subject is articulated for, and
        exposes no animation internals -- names, labels and required regions
        only.
        """
        from motion_engine.catalog import catalog_payload

        return catalog_payload()

    @app.post("/api/v1/projects", response_model=ProjectResponse, status_code=201)
    async def create_project(body: CreateProjectRequest):
        value = Project(
            new_id("prj"), body.name, body.description, body.owner_id,
            metadata=body.metadata,
        )
        repos.projects.save(value); return _project(value)

    @app.get("/api/v1/projects", response_model=PaginatedResponse)
    async def projects(limit: int=Query(50, ge=1, le=100), offset: int=Query(0, ge=0)):
        return _page([_project(v).model_dump() for v in repos.projects.list()],
                     limit, offset)

    @app.get("/api/v1/projects/{project_id}", response_model=ProjectResponse)
    async def project(project_id: str):
        return _project(require(repos.projects, project_id, "PROJECT_NOT_FOUND"))

    @app.patch("/api/v1/projects/{project_id}", response_model=ProjectResponse)
    async def update_project(project_id: str, body: UpdateProjectRequest):
        value = require(repos.projects, project_id, "PROJECT_NOT_FOUND")
        if body.name is not None: value.name = body.name
        if body.description is not None: value.description = body.description
        if body.metadata is not None: value.metadata = body.metadata
        from platform_runtime.models import now
        value.updated_at = now(); repos.projects.save(value)
        return _project(value)

    @app.get("/api/v1/projects/{project_id}/revisions", response_model=PaginatedResponse)
    async def project_revisions(project_id: str, limit: int=Query(50,le=100), offset:int=0):
        require(repos.projects, project_id, "PROJECT_NOT_FOUND")
        values=[_revision(v).model_dump() for v in repos.revisions.list()
                if v.project_id==project_id]
        return _page(values, limit, offset)

    @app.get("/api/v1/projects/{project_id}/jobs", response_model=PaginatedResponse)
    async def project_jobs(project_id: str, limit:int=Query(50,le=100), offset:int=0):
        require(repos.projects, project_id, "PROJECT_NOT_FOUND")
        values=[_job(v).model_dump() for v in repos.jobs.list()
                if v.project_id==project_id]
        return _page(values, limit, offset)

    @app.post("/api/v1/jobs", response_model=JobResponse, status_code=202)
    async def create_job(body: CreateJobRequest):
        project_value = require(
            repos.projects, body.project_id, "PROJECT_NOT_FOUND"
        )
        if body.parent_revision_id is not None:
            parent = require(
                repos.revisions, body.parent_revision_id, "REVISION_NOT_FOUND"
            )
            if parent.project_id != body.project_id:
                raise HTTPException(409, {
                    "code": "INVALID_PARENT_REVISION",
                    "message": "Parent revision belongs to another project",
                })
        job = GenerationJob(
            new_id("job"), body.project_id, new_id("ses"), body.prompt,
            body.generation_domain, body.requested_outputs, body.quality_mode,
            body.refinement_level,
            body.animation_preset, body.animation_duration,
            body.animation_fps, body.video_quality,
            body.motion_mode, body.motion_clip, body.motion_style,
            parent_revision_id=body.parent_revision_id,
        )
        if body.auto_confirm: confirmations.auto.add(job.job_id)
        queued = ProgressEvent(
            new_id("evt"), job.job_id, body.parent_revision_id,
            JobStage.QUEUE, JobStatus.QUEUED, 0, "job_queued"
        )
        repos.events.save(queued)
        await scheduler.enqueue(project_value, job)
        return _job(job)

    @app.get("/api/v1/jobs", response_model=PaginatedResponse)
    async def jobs(limit:int=Query(50,ge=1,le=100), offset:int=Query(0,ge=0),
                   status:str|None=None, project_id:str|None=None):
        values=repos.jobs.list()
        if status: values=[v for v in values if v.status.value==status]
        if project_id: values=[v for v in values if v.project_id==project_id]
        return _page([_job(v).model_dump() for v in values],limit,offset)

    @app.get("/api/v1/jobs/{job_id}", response_model=JobResponse)
    async def job(job_id: str):
        return _job(require(repos.jobs, job_id, "JOB_NOT_FOUND"))

    @app.post("/api/v1/jobs/{job_id}/confirm")
    async def confirm(job_id: str, body: ConfirmJobRequest):
        value=require(repos.jobs,job_id,"JOB_NOT_FOUND")
        if value.status is not JobStatus.AWAITING_CONFIRMATION:
            raise HTTPException(409,{"code":"CONFIRMATION_NOT_PENDING",
                                     "message":"Job is not awaiting confirmation"})
        if not deferred.resolve(job_id, body.approved):
            raise HTTPException(409,{"code":"CONFIRMATION_NOT_PENDING",
                                     "message":"Confirmation provider is not pending"})
        return {"job_id":job_id,"approved":body.approved,"comment":body.comment}

    @app.post("/api/v1/jobs/{job_id}/cancel")
    async def cancel(job_id: str, body: CancelJobRequest):
        value=require(repos.jobs,job_id,"JOB_NOT_FOUND")
        if value.status in {JobStatus.COMPLETED,JobStatus.FAILED,JobStatus.CANCELLED}:
            raise HTTPException(409,{"code":"JOB_ALREADY_TERMINAL",
                                     "message":"Job is already terminal"})
        accepted=await scheduler.cancel(job_id,body.reason)
        return {"job_id":job_id,"accepted":accepted}

    @app.post("/api/v1/jobs/{job_id}/resume")
    async def resume(job_id: str):
        require(repos.jobs,job_id,"JOB_NOT_FOUND")
        raise HTTPException(409,{"code":"INVALID_JOB_STATE",
          "message":"Full Blender scene restoration is not available"})

    @app.get("/api/v1/jobs/{job_id}/events", response_model=PaginatedResponse)
    async def job_events(job_id:str,limit:int=Query(100,le=500),offset:int=0):
        require(repos.jobs,job_id,"JOB_NOT_FOUND")
        values=[asdict(v) for v in repos.events.list() if v.job_id==job_id]
        for value in values:
            value["stage"]=value["stage"].value; value["status"]=value["status"].value
        return _page(values,limit,offset)

    @app.get("/api/v1/jobs/{job_id}/artifacts", response_model=PaginatedResponse)
    async def job_artifacts(job_id:str,limit:int=Query(100,le=500),offset:int=0):
        require(repos.jobs,job_id,"JOB_NOT_FOUND")
        values=[_artifact(v).model_dump() for v in repos.artifacts.list()
                if v.job_id==job_id]
        return _page(values,limit,offset)

    @app.get("/api/v1/jobs/{job_id}/stream")
    async def stream(job_id:str,request:Request):
        require(repos.jobs,job_id,"JOB_NOT_FOUND")
        last=request.headers.get("Last-Event-ID")
        async def generate():
            delivered=last
            while True:
                events=[v for v in repos.events.list() if v.job_id==job_id]
                start=0
                if delivered:
                    ids=[v.event_id for v in events]
                    start=ids.index(delivered)+1 if delivered in ids else 0
                for event in events[start:]:
                    delivered=event.event_id
                    data=asdict(event); data["stage"]=event.stage.value
                    data["status"]=event.status.value
                    yield f"id: {event.event_id}\nevent: progress\ndata: {json.dumps(data,default=str)}\n\n"
                current=repos.jobs.get(job_id)
                if current and current.status in {
                    JobStatus.COMPLETED,JobStatus.FAILED,JobStatus.CANCELLED
                } and delivered:
                    break
                yield "event: heartbeat\ndata: {}\n\n"
                await asyncio.sleep(1)
        return StreamingResponse(generate(),media_type="text/event-stream",
          headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

    @app.get("/api/v1/revisions/{revision_id}",response_model=RevisionResponse)
    async def revision(revision_id:str):
        return _revision(require(repos.revisions,revision_id,"REVISION_NOT_FOUND"))

    @app.get("/api/v1/revisions/{revision_id}/artifacts",response_model=PaginatedResponse)
    async def revision_artifacts(revision_id:str,limit:int=Query(100,le=500),offset:int=0):
        require(repos.revisions,revision_id,"REVISION_NOT_FOUND")
        values=[_artifact(v).model_dump() for v in repos.artifacts.list()
                if v.revision_id==revision_id]
        return _page(values,limit,offset)

    @app.get("/api/v1/revisions/{revision_id}/manifest")
    async def revision_manifest(revision_id:str):
        values=[v for v in repos.artifacts.list()
                if v.revision_id==revision_id and v.type is ArtifactType.JSON_MANIFEST]
        if not values: raise HTTPException(404,{"code":"ARTIFACT_NOT_FOUND",
                                                "message":"Manifest not found"})
        return _artifact(values[0])

    @app.get("/api/v1/revisions/{revision_id}/model",
             response_model=ArtifactResponse)
    async def revision_model(revision_id: str):
        require(repos.revisions, revision_id, "REVISION_NOT_FOUND")
        values = [value for value in repos.artifacts.list()
                  if value.revision_id == revision_id
                  and value.type is ArtifactType.GLB_MODEL]
        if not values:
            raise HTTPException(404, {"code": "ARTIFACT_NOT_FOUND",
                                      "message": "Revision has no GLB model"})
        return _artifact(values[0])

    @app.get("/api/v1/revisions/{revision_id}/videos",
             response_model=PaginatedResponse)
    async def revision_videos(revision_id: str):
        require(repos.revisions, revision_id, "REVISION_NOT_FOUND")
        allowed = {ArtifactType.MP4_TURNTABLE, ArtifactType.MP4_ANIMATION,
                   ArtifactType.WEBM_TURNTABLE}
        values = [_artifact(item).model_dump() for item in repos.artifacts.list()
                  if item.revision_id == revision_id and item.type in allowed]
        return _page(values, 50, 0)

    @app.get("/api/v1/artifacts/{artifact_id}",response_model=ArtifactResponse)
    async def artifact(artifact_id:str):
        return _artifact(require(repos.artifacts,artifact_id,"ARTIFACT_NOT_FOUND"))

    @app.get("/api/v1/artifacts/{artifact_id}/model-metadata")
    async def model_metadata(artifact_id: str):
        value = require(repos.artifacts, artifact_id, "ARTIFACT_NOT_FOUND")
        revision_id = value.revision_id
        values = [item for item in repos.artifacts.list()
                  if item.revision_id == revision_id
                  and item.type is ArtifactType.MODEL_METADATA]
        if not values:
            raise HTTPException(404, {"code": "ARTIFACT_NOT_FOUND",
                                      "message": "Model metadata not found"})
        path = artifacts.resolve(values[0])
        return json.loads(path.read_text(encoding="utf-8"))

    @app.get("/api/v1/artifacts/{artifact_id}/video-metadata")
    async def video_metadata(artifact_id: str):
        value = require(repos.artifacts, artifact_id, "ARTIFACT_NOT_FOUND")
        values = [item for item in repos.artifacts.list()
                  if item.revision_id == value.revision_id
                  and item.type is ArtifactType.ANIMATION_METADATA]
        if not values:
            raise HTTPException(404, {"code": "ARTIFACT_NOT_FOUND",
                                      "message": "Video metadata not found"})
        return json.loads(artifacts.resolve(values[0]).read_text(encoding="utf-8"))

    @app.get("/api/v1/artifacts/{artifact_id}/download")
    async def download(artifact_id:str, request: Request):
        value=require(repos.artifacts,artifact_id,"ARTIFACT_NOT_FOUND")
        try: path=artifacts.resolve(value)
        except (ValueError,FileNotFoundError):
            raise HTTPException(404,{"code":"ARTIFACT_NOT_FOUND",
                                     "message":"Artifact content not found"})
        etag = f'"{value.sha256}"'
        if request.headers.get("If-None-Match") == etag:
            return Response(status_code=304, headers={"ETag": etag})
        filename=value.storage_key.rsplit("/",1)[-1]
        common = {
            "ETag": etag, "Cache-Control": "public, max-age=31536000, immutable",
            "Accept-Ranges": "bytes",
        }
        range_header = request.headers.get("Range")
        if range_header and value.type in {
            ArtifactType.GLB_MODEL, ArtifactType.MP4_TURNTABLE,
            ArtifactType.MP4_ANIMATION, ArtifactType.WEBM_TURNTABLE,
        }:
            import re
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
            if not match:
                return Response(status_code=416, headers=common)
            start = int(match.group(1) or 0)
            end = int(match.group(2) or value.size-1)
            if start > end or end >= value.size:
                return Response(status_code=416, headers=common)
            with path.open("rb") as handle:
                handle.seek(start); content = handle.read(end-start+1)
            return Response(
                content, status_code=206, media_type=value.mime_type,
                headers={**common, "Content-Range":
                         f"bytes {start}-{end}/{value.size}",
                         "Content-Disposition":
                         f'attachment; filename="{filename}"'},
            )
        return FileResponse(
            path, media_type=value.mime_type, filename=filename,
            headers=common,
        )

    @app.get("/api/v1/workers",response_model=PaginatedResponse)
    async def workers():
        value=await worker.health()
        return _page([WorkerResponse(
            worker_id=value.worker_id,status=value.status,
            capabilities=asdict(value.capabilities)).model_dump()],100,0)

    @app.get("/api/v1/workers/{worker_id}",response_model=WorkerResponse)
    @app.get("/api/v1/workers/{worker_id}/health",response_model=WorkerResponse)
    async def worker_health(worker_id:str):
        if worker_id!=worker.worker_id:
            raise HTTPException(404,{"code":"WORKER_UNAVAILABLE",
                                     "message":"Worker not found"})
        value=await worker.health()
        return WorkerResponse(worker_id=value.worker_id,status=value.status,
                              capabilities=asdict(value.capabilities))
    return app
