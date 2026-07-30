"""Serve retained M11 artifacts through the real built Web Studio UI."""

from pathlib import Path
import json

from fastapi import FastAPI
from fastapi.responses import FileResponse
import uvicorn

PROJECT = Path(__file__).resolve().parents[2]
DIST = PROJECT / "web_studio" / "dist"
ROOTS = {
    "rev_99b5ef689f684292b39259f657c2c923":
        PROJECT / "artifacts/projects/prj_0a3aa005b9054e409681953d41b21dbe/"
        "revisions/rev_99b5ef689f684292b39259f657c2c923",
    "rev_ba5d3ae16d9d4a3c9eb8618000d95f06":
        PROJECT / "artifacts/projects/prj_bf7ca64ec5754c4db4fb0c16d02d1def/"
        "revisions/rev_ba5d3ae16d9d4a3c9eb8618000d95f06",
    "rev_02699ffe48434aafa28dfa990810496f":
        PROJECT / "artifacts/projects/prj_102892be95554e4a9d249a8cc1f317e7/"
        "revisions/rev_02699ffe48434aafa28dfa990810496f",
    "rev_7d9a9e0461fc4cb39b8e67ec8993c9a8":
        PROJECT / "artifacts/projects/prj_6d4073348f3e4749bd24499fbc136d31/"
        "revisions/rev_7d9a9e0461fc4cb39b8e67ec8993c9a8",
}
app = FastAPI()


def manifest(revision_id):
    return json.loads((ROOTS[revision_id]/"metadata/manifest.json").read_text())


@app.get("/api/v1/revisions/{revision_id}")
def revision(revision_id: str):
    data = manifest(revision_id)
    quality = json.loads(
        (ROOTS[revision_id]/"metadata/quality-report.json").read_text()
    )
    return {
        "revision_id": revision_id, "project_id": data["project_id"],
        "job_id": data["job_id"], "parent_revision_id": None,
        "revision_number": 1, "prompt": "M11 retained viewer validation",
        "artifact_ids": [item["artifact_id"] for item in data["artifacts"]],
        "quality_report": quality, "created_at": data["created_at"],
    }


@app.get("/api/v1/revisions/{revision_id}/artifacts")
def artifacts(revision_id: str):
    data = manifest(revision_id)
    items = []
    for item in data["artifacts"]:
        items.append({
            **{key: item[key] for key in (
                "artifact_id", "project_id", "revision_id", "job_id", "size",
                "sha256", "created_at",
            )},
            "type": item["type"], "mime_type": item["mime_type"],
            "download_url": f"/api/v1/artifacts/{item['artifact_id']}/download",
            "preview_url": (
                f"/api/v1/artifacts/{item['artifact_id']}/download"
                if item["type"] == "png_preview" else None
            ),
        })
    return {"items": items, "limit": 50, "offset": 0, "total": len(items)}


@app.get("/api/v1/artifacts/{artifact_id}/download")
def download(artifact_id: str):
    for revision_id, root in ROOTS.items():
        for item in manifest(revision_id)["artifacts"]:
            if item["artifact_id"] == artifact_id:
                return FileResponse(PROJECT/"artifacts"/item["storage_key"],
                                    media_type=item["mime_type"])
    raise RuntimeError("artifact not found")


@app.get("/{path:path}")
def studio(path: str):
    target = DIST/path
    return FileResponse(target if target.is_file() else DIST/"index.html")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8011, log_level="warning")
