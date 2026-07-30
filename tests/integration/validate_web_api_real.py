"""Real HTTP/SSE validation; requires API, Ollama, MCP, and Blender worker."""

from __future__ import annotations

import argparse
import hashlib
import json
import time

import httpx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["lamp", "creature"])
    args = parser.parse_args()
    prompt = {
        "lamp": "Create a polished modern adjustable desk lamp using safe procedural components.",
        "creature": "Create a stylized dark-fantasy horned quadruped creature blockout.",
    }[args.kind]
    base = "http://127.0.0.1:8000"
    with httpx.Client(base_url=base, timeout=30) as client:
        project = client.post("/api/v1/projects", json={
            "name": f"API real {args.kind}"
        }).raise_for_status().json()
        job = client.post("/api/v1/jobs", json={
            "project_id": project["project_id"], "prompt": prompt,
            "generation_domain": "auto", "quality_mode": "balanced",
            "auto_confirm": False,
            "requested_outputs": [
                "png_preview", "glb_model", "json_metadata"
            ],
        }).raise_for_status().json()
        job_id = job["job_id"]
        observed = []
        deadline = time.monotonic()+900
        approved = False
        while time.monotonic() < deadline:
            current = client.get(f"/api/v1/jobs/{job_id}").raise_for_status().json()
            events = client.get(
                f"/api/v1/jobs/{job_id}/events"
            ).raise_for_status().json()["items"]
            observed = [event["message"] for event in events]
            if current["status"] == "awaiting_confirmation" and not approved:
                client.post(f"/api/v1/jobs/{job_id}/confirm", json={
                    "approved": True, "comment": "real integration approval"
                }).raise_for_status()
                approved = True
            if current["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(.5)
        if current["status"] != "completed":
            raise RuntimeError(f"Job did not complete: {current}")
        artifact_values = client.get(
            f"/api/v1/jobs/{job_id}/artifacts"
        ).raise_for_status().json()["items"]
        preview = next(item for item in artifact_values
                       if item["type"] == "png_preview")
        response = client.get(preview["download_url"]).raise_for_status()
        if response.headers["content-type"].split(";")[0] != "image/png":
            raise RuntimeError("Downloaded preview MIME type is not image/png")
        digest = hashlib.sha256(response.content).hexdigest()
        if digest != preview["sha256"]:
            raise RuntimeError("Downloaded preview hash mismatch")
        model = next(item for item in artifact_values
                     if item["type"] == "glb_model")
        model_response = client.get(model["download_url"]).raise_for_status()
        if model_response.headers["content-type"].split(";")[0] \
                != "model/gltf-binary":
            raise RuntimeError("Downloaded model MIME is not model/gltf-binary")
        model_digest = hashlib.sha256(model_response.content).hexdigest()
        if model_digest != model["sha256"]:
            raise RuntimeError("Downloaded model hash mismatch")
        if model_response.content[:4] != b"glTF":
            raise RuntimeError("Downloaded model is not GLB")
        metadata = client.get(
            f"/api/v1/artifacts/{model['artifact_id']}/model-metadata"
        ).raise_for_status().json()
        if metadata["node_count"] < 1 or metadata["mesh_count"] < 1:
            raise RuntimeError("Exported model has no nodes or meshes")
        partial = client.get(
            model["download_url"], headers={"Range": "bytes=0-11"}
        )
        if partial.status_code != 206 or partial.content[:4] != b"glTF":
            raise RuntimeError("GLB byte-range delivery failed")
        required = {
            "job_queued", "planning_started", "confirmation_required",
            "execution_started", "render_completed", "visual_review_ready",
            "artifacts_registering", "job_completed",
        }
        if not required <= set(observed):
            raise RuntimeError(f"Missing events: {sorted(required-set(observed))}")
        print("REAL_API_RESULT=" + json.dumps({
            "kind": args.kind, "project_id": project["project_id"],
            "job_id": job_id, "revision_id": current["revision_id"],
            "events": observed, "artifact_count": len(artifact_values),
            "preview_artifact_id": preview["artifact_id"],
            "preview_sha256": digest, "preview_size": len(response.content),
            "mime_type": response.headers["content-type"],
            "model_artifact_id": model["artifact_id"],
            "model_download_url": model["download_url"],
            "model_sha256": model_digest,
            "model_size": len(model_response.content),
            "model_mime_type": model_response.headers["content-type"],
            "model_metadata": metadata,
            "status": current["status"],
        }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
