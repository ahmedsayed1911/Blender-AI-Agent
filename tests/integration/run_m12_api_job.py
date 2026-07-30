"""Manual real API animation job validation."""
import json,sys,time
from pathlib import Path
PROJECT=Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:sys.path.insert(0,str(PROJECT))
from fastapi.testclient import TestClient
from web_backend.app import create_app
PROMPTS={
"lamp":"Create a refined modern adjustable desk lamp and produce a clean 360-degree product turntable video with a studio background.",
"creature":"Create a refined stylized dark-fantasy quadruped creature and produce a short dramatic idle preview with subtle head movement, torso breathing, and tail sway."}
def main():
    subject=sys.argv[1];started=time.monotonic()
    preset="turntable_360" if subject=="lamp" else "creature_idle"
    output="mp4_turntable" if subject=="lamp" else "mp4_animation"
    with TestClient(create_app()) as client:
        print("HEALTH",json.dumps(client.get("/health").json()),flush=True)
        project=client.post("/api/v1/projects",json={
            "name":f"M12 {subject}","description":"real animation validation"}).json()
        response=client.post("/api/v1/jobs",json={
            "project_id":project["project_id"],"prompt":PROMPTS[subject],
            "generation_domain":"hard_surface_product" if subject=="lamp" else "stylized_creature",
            "requested_outputs":["png_preview","glb_model",output,"animation_metadata"],
            "quality_mode":"quality","refinement_level":"presentation",
            "animation_preset":preset,"animation_duration":4,
            "animation_fps":12,"video_quality":"draft","auto_confirm":True})
        response.raise_for_status();job=response.json();last=None
        while job["status"] not in {"completed","failed","cancelled"}:
            time.sleep(3);job=client.get(f"/api/v1/jobs/{job['job_id']}").json()
            state=(job["status"],job["progress_percent"])
            if state!=last:print("PROGRESS",state,flush=True);last=state
        print("JOB",json.dumps(job),flush=True)
        if job["status"]!="completed":raise RuntimeError(job["error"])
        revision=client.get(f"/api/v1/revisions/{job['revision_id']}").json()
        videos=client.get(f"/api/v1/revisions/{job['revision_id']}/videos").json()
        artifacts=client.get(f"/api/v1/revisions/{job['revision_id']}/artifacts").json()
        print("REVISION",json.dumps(revision),flush=True)
        print("VIDEOS",json.dumps(videos),flush=True)
        print("ARTIFACT_TYPES",[x["type"] for x in artifacts["items"]],flush=True)
        video=videos["items"][0]
        partial=client.get(video["download_url"],headers={"Range":"bytes=0-31"})
        print("RANGE",partial.status_code,partial.headers.get("content-range"),flush=True)
    print("TOTAL_SECONDS",round(time.monotonic()-started,3),flush=True)
if __name__=="__main__":main()
