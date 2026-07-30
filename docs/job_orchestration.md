# Job orchestration and web-ready persistence

`platform_runtime` wraps the accepted Ollama, MCP, Blender, rendering, and
read-only Vision pipeline without introducing a web framework.

## Local commands

Start a factory Blender bridge, then run:

```text
python run_job.py create "Create a modern desk lamp" --domain auto --quality balanced
python run_job.py create "Create a modern desk lamp" --yes
python run_job.py status <job_id>
python run_job.py events <job_id>
python run_job.py artifacts <job_id>
python run_job.py cancel <job_id>
python run_job.py resume <job_id>
```

`--yes` is explicit automated confirmation. Without it, the console
confirmation provider requires `y` or `yes`.

## Persistence and artifacts

SQLite records are stored in `artifacts/platform/platform.db`. Public records
contain stable IDs and POSIX-style storage keys, never machine-local absolute
paths. Revision files are confined to:

```text
artifacts/projects/<project_id>/revisions/<revision_id>/
  previews/
  models/
  videos/
  metadata/
  logs/
```

Artifact names reject traversal, drive prefixes, UNC paths, separators, and
invalid filenames. Each artifact record includes SHA-256, byte size, MIME type,
and a stable artifact ID. Completed revisions include a manifest.

## Revisions and resumption

Revision records are immutable snapshots. A later repair or user change should
create a child revision; old artifacts are retained.

Milestone 7 safely supports persisted pre-execution metadata and post-render
Vision/artifact stages. It does not repeat committed Blender mutations.
Restoring an arbitrary in-progress Blender scene is not yet supported, so the
CLI reports such jobs as non-resumable instead of guessing.

## Worker and future web integration

`IBlenderWorker`, repository interfaces, `IProgressEventSink`,
`IConfirmationProvider`, and `IArtifactStore` are framework-neutral. A future
backend may stream the persisted `ProgressEvent` records with SSE or WebSocket,
but no FastAPI, authentication, distributed scheduling, or frontend is included
in this milestone.

Cancellation is cooperative: it prevents new stages and Tool work from
starting. It does not kill Blender or Ollama processes. Existing safe Tool
registration, MCP validation, rollback, and read-only Vision boundaries remain
authoritative.
# Model export

GLB is an opt-in post-generation output. After the confirmed design transaction
and PNG render, `LocalBlenderWorker` calls the automatically discovered
`export_glb` MCP Tool with blueprint-owned object names. `JobRunner` validates
and registers the GLB and its metadata beneath the same revision, emits
`model_export_started`, `model_export_completed`,
`model_validation_completed`, and `artifact_registered`, then writes the
manifest. PNG-only jobs skip this stage.
