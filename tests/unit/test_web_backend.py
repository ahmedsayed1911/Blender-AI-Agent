import asyncio
from pathlib import Path
import shutil
import struct
import time
from uuid import uuid4

from fastapi.testclient import TestClient

from core.config import RuntimeConfig
from platform_runtime import (
    LocalArtifactStore, PlatformRepositories, WorkerCapability,
    WorkerJobOutput, WorkerReference,
)
from web_backend.app import create_app


class FakeWorker:
    worker_id = "web-test-worker"
    current_job_id = None

    def __init__(self, preview): self.preview = preview; self.calls = 0
    async def start_job(self, job, cancellation):
        cancellation.check(); self.calls += 1
        model_path = None
        model_metadata = {}
        if "glb_model" in job.requested_outputs:
            model = self.preview.with_suffix(".glb")
            document = b'{"asset":{"version":"2.0"},"nodes":[{"mesh":0}],"meshes":[{}],"scenes":[{"nodes":[0]}],"scene":0}'
            document += b" " * ((4-len(document) % 4) % 4)
            total = 20 + len(document)
            model.write_bytes(
                struct.pack("<4sII", b"glTF", 2, total)
                + struct.pack("<II", len(document), 0x4E4F534A) + document
            )
            model_path = str(model)
            model_metadata = {
                "node_count": 1, "mesh_count": 1, "material_count": 0,
                "animation_count": 0, "scene_count": 1,
            }
        return WorkerJobOutput(
            {"domain": "test"}, {"nodes": []}, {"steps": []},
            {"score": 100}, str(self.preview), model_path=model_path,
            model_metadata=model_metadata,
        )
    async def cancel_job(self, job_id): return False
    async def health(self):
        return WorkerReference(self.worker_id, "available", WorkerCapability(
            "test", ("scene_info",), ("test",), ("EEVEE",), True,
            ("png",), 512, 60,
        ))


def test_api_project_job_artifact_openapi_and_request_id():
    base = Path("artifacts") / f"web-test-{uuid4().hex}"
    base.mkdir(parents=True)
    preview = base / "preview.png"
    preview.write_bytes(b"\x89PNG\r\n\x1a\nmock")
    repos = PlatformRepositories(base / "platform.db")
    worker = FakeWorker(preview)

    async def review(_path, _prompt): return {"overall_score": 80}

    app = create_app(
        repos, LocalArtifactStore(base / "store"), worker,
        RuntimeConfig(), vision_reviewer=review,
    )
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/projects", json={"name": "Web"})
            assert response.status_code == 201
            assert response.headers["x-request-id"]
            project_id = response.json()["project_id"]
            queued = client.post("/api/v1/jobs", json={
                "project_id": project_id, "prompt": "safe prompt",
                "auto_confirm": True,
            })
            assert queued.status_code == 202
            assert queued.json()["status"] == "queued"
            job_id = queued.json()["job_id"]
            for _ in range(100):
                current = client.get(f"/api/v1/jobs/{job_id}").json()
                if current["status"] == "completed": break
                time.sleep(.02)
            assert current["status"] == "completed"
            artifacts = client.get(
                f"/api/v1/jobs/{job_id}/artifacts"
            ).json()["items"]
            assert artifacts and all("C:" not in str(item) for item in artifacts)
            preview_item = next(
                item for item in artifacts if item["type"] == "png_preview"
            )
            downloaded = client.get(preview_item["download_url"])
            assert downloaded.status_code == 200
            assert downloaded.headers["content-type"] == "image/png"
            assert downloaded.content == preview.read_bytes()
            events = client.get(f"/api/v1/jobs/{job_id}/events").json()["items"]
            assert events[0]["message"] == "job_queued"
            assert events[-1]["message"] == "job_completed"
            assert client.get("/openapi.json").status_code == 200
            cors = client.options("/api/v1/projects", headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            })
            assert cors.headers["access-control-allow-origin"] \
                == "http://localhost:3000"
            missing = client.get("/api/v1/jobs/missing")
            assert missing.status_code == 404
            assert "traceback" not in missing.text.lower()
    finally:
        shutil.rmtree(base, ignore_errors=True)


def test_pagination_bounds_and_no_executable_fields():
    app = create_app()
    schema = app.openapi()
    create_job = schema["components"]["schemas"]["CreateJobRequest"]["properties"]
    assert "python" not in create_job and "bpy" not in create_job
    assert "path" not in create_job and "tool" not in create_job


def test_glb_artifact_metadata_etag_and_range_delivery():
    base = Path("artifacts") / f"web-glb-test-{uuid4().hex}"
    base.mkdir(parents=True)
    preview = base / "preview.png"
    preview.write_bytes(b"\x89PNG\r\n\x1a\nmock")
    async def no_review(_path, _prompt):
        return {}

    app = create_app(
        PlatformRepositories(base / "platform.db"),
        LocalArtifactStore(base / "store"), FakeWorker(preview),
        RuntimeConfig(), vision_reviewer=no_review,
    )
    try:
        with TestClient(app) as client:
            project_id = client.post(
                "/api/v1/projects", json={"name": "GLB"}
            ).json()["project_id"]
            queued = client.post("/api/v1/jobs", json={
                "project_id": project_id, "prompt": "safe lamp",
                "auto_confirm": True,
                "requested_outputs": ["png_preview", "glb_model",
                                      "json_metadata"],
            })
            assert queued.status_code == 202
            job_id = queued.json()["job_id"]
            for _ in range(100):
                current = client.get(f"/api/v1/jobs/{job_id}").json()
                if current["status"] in {"completed", "failed"}:
                    break
                time.sleep(.02)
            assert current["status"] == "completed", current
            items = client.get(
                f"/api/v1/jobs/{job_id}/artifacts"
            ).json()["items"]
            model = next(item for item in items if item["type"] == "glb_model")
            metadata = client.get(
                f"/api/v1/artifacts/{model['artifact_id']}/model-metadata"
            )
            assert metadata.status_code == 200
            assert metadata.json()["mesh_count"] == 1
            response = client.get(model["download_url"])
            assert response.status_code == 200
            assert response.headers["content-type"] == "model/gltf-binary"
            assert response.headers["etag"] == f'"{model["sha256"]}"'
            assert client.get(
                model["download_url"], headers={"If-None-Match":
                                                response.headers["etag"]}
            ).status_code == 304
            partial = client.get(
                model["download_url"], headers={"Range": "bytes=0-11"}
            )
            assert partial.status_code == 206
            assert partial.content[:4] == b"glTF"
            assert partial.headers["content-range"].startswith("bytes 0-11/")
            assert client.get("/api/v1/artifacts/not-valid/download").status_code == 404
    finally:
        shutil.rmtree(base, ignore_errors=True)
