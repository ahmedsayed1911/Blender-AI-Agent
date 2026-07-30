"""Manual real-environment Milestone 11 API validation (not a unit test)."""

import json
import time
from pathlib import Path
import sys

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from fastapi.testclient import TestClient

from web_backend.app import create_app

PROMPTS = {
    "lamp": (
        "Create a refined modern adjustable desk lamp with a weighted circular "
        "base, connected articulated arms, visible pivot housings, a rounded "
        "open lamp shade, bulb housing, and a visible cable. Produce a studio "
        "preview and GLB."
    ),
    "creature": (
        "Create a refined stylized dark-fantasy quadruped creature with a heavy "
        "connected torso, curved neck, defined head and jaw, four segmented "
        "grounded legs, a tapered curved tail, paired horns, glowing eyes, and "
        "a readable dorsal-spine silhouette. Produce a dramatic preview and GLB."
    ),
}


def main():
    started = time.monotonic()
    selected = sys.argv[1:] or list(PROMPTS)
    with TestClient(create_app()) as client:
        print("HEALTH", json.dumps(client.get("/health").json()))
        for subject in selected:
            prompt = PROMPTS[subject]
            project = client.post("/api/v1/projects", json={
                "name": f"Milestone 11 {subject.title()}",
                "description": "Real controlled geometry validation",
            }).json()
            response = client.post("/api/v1/jobs", json={
                "project_id": project["project_id"], "prompt": prompt,
                "generation_domain": (
                    "hard_surface_product" if subject == "lamp"
                    else "stylized_creature"
                ),
                "requested_outputs": ["png_preview", "glb_model", "json_metadata"],
                "quality_mode": "quality",
                "refinement_level": "presentation",
                "auto_confirm": True,
            })
            response.raise_for_status()
            job = response.json()
            while job["status"] not in {"completed", "failed", "cancelled"}:
                time.sleep(2)
                job = client.get(f"/api/v1/jobs/{job['job_id']}").json()
                print(subject, job["status"], job["progress_percent"])
            print("JOB", subject, json.dumps(job))
            if job["status"] != "completed":
                raise RuntimeError(f"{subject} failed: {job.get('error')}")
            revision = client.get(
                f"/api/v1/revisions/{job['revision_id']}"
            ).json()
            artifacts = client.get(
                f"/api/v1/revisions/{job['revision_id']}/artifacts"
            ).json()
            print("REVISION", subject, json.dumps(revision))
            print("ARTIFACTS", subject, json.dumps(artifacts))
    print("TOTAL_SECONDS", round(time.monotonic()-started, 3))


if __name__ == "__main__":
    main()
