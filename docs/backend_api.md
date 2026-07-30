# Local backend API

Start the external API process:

```text
python -m uvicorn web_backend.app:create_app --factory --host 127.0.0.1 --port 8000
```

For browser-viewable output, include `requested_outputs` with
`png_preview`, `glb_model`, and `json_metadata`. Model downloads remain
artifact-ID based and support immutable ETags and GLB byte ranges. See
[Model artifact API](model_artifact_api.md).

The React Studio uses the project, job, event stream, confirmation,
cancellation, revision, artifact, worker, and health endpoints exclusively.
Local development origins on ports 5173 and 5174 are explicitly allowed;
wildcard credentialed CORS is not enabled. Follow-up jobs validate that
`parent_revision_id` belongs to the submitted project.

The API, Ollama, MCP server, and Blender worker remain separate processes.
Blender does not import FastAPI.

## Basic flow

```powershell
$project = Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/api/v1/projects `
  -ContentType application/json -Body '{"name":"Local Studio"}'

$jobBody = @{
  project_id = $project.project_id
  prompt = "Create a modern desk lamp"
  quality_mode = "balanced"
  auto_confirm = $false
} | ConvertTo-Json

$job = Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/api/v1/jobs `
  -ContentType application/json -Body $jobBody

Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/v1/jobs/$($job.job_id)/confirm" `
  -ContentType application/json -Body '{"approved":true}'
```

Progress uses `GET /api/v1/jobs/{job_id}/stream`. The SSE stream replays
persisted events, accepts `Last-Event-ID`, emits heartbeats, and closes after a
terminal event. Artifact downloads accept only stable artifact IDs:

```text
GET /api/v1/artifacts/<artifact_id>/download
```

Raw paths, Python, `bpy`, Tool calls, and executable configuration are not API
inputs. CORS defaults to localhost ports 3000 and 5173. Public errors include a
request ID and never include tracebacks.

The local scheduler is FIFO with one active Blender Job. It is an in-process
Milestone 8 implementation; Redis, Celery, authentication, cloud deployment,
and distributed recovery are intentionally out of scope.
# Animation outputs

Jobs accept allowlisted `mp4_turntable`, `mp4_animation`, and
`animation_metadata` outputs. Video listings and sanitized metadata are
available through revision/artifact endpoints. MP4 downloads support ETags,
immutable caching, and byte ranges.
