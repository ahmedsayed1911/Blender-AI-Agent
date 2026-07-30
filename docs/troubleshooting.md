# Troubleshooting

- **Blender unavailable:** start Blender, enable the add-on, and check that
  `127.0.0.1:8765` is free.
- **Add-on unavailable:** keep `blender_addon` and `core` as sibling packages
  and inspect Blender's system console.
- **MCP startup failure:** run `python -m mcp_server.server` directly and
  verify `python -m pip show mcp fastmcp`.
- **Timeout:** increase `BAA_MCP_TIMEOUT` or `BAA_BLENDER_TIMEOUT`.
- **Ollama unavailable:** check `http://127.0.0.1:11434/api/version`.
- **Model missing:** run `ollama pull qwen3-coder-next:latest` or configure
  `BAA_OLLAMA_MODEL`.
- **Malformed or unknown tool request:** the adapter rejects it before MCP
  execution; arbitrary operations and Python are never accepted.
- **Plan rejected:** inspect the schema, dependency, or safety-policy error;
  Blender is unchanged before validation and confirmation.
- **Partial execution:** inspect `rollback_verified`; false requires manual
  scene inspection.
- **Name exists:** exact unique names are required; `.001` suffixes are
  deliberately rejected.
- **Render failed:** the completed scene is preserved. Inspect
  `RENDER_FAILED`, camera availability, timeout, and preview-directory errors.
- **Invalid preview directory:** `BAA_PREVIEW_OUTPUT_DIR` must be relative to
  the project and cannot contain traversal outside it.
- **Eevee enum difference:** the public tool remains
  `BLENDER_EEVEE_NEXT`; the Blender adapter maps to the installed Blender 5.2
  `BLENDER_EEVEE` runtime identifier.
# Design-intelligence errors

- **Unsupported room/style/component:** use the built-in allowlists documented
  in `docs/design_intelligence.md` and `docs/component_library.md`.
- **Room too small:** increase validated room dimensions or request fewer
  components; the layout is rejected before Blender mutation.
- **Overlap/walkway failure:** inspect the reported component IDs, bounds, and
  measured primary walkway.
- **Camera transform mismatch:** semantic plans must use
  `frame_camera_on_objects`; post-validation recognizes its intentional camera
  transform.
# GLB and viewer

- **Model endpoint returns 404:** verify the job explicitly requested
  `glb_model` and completed; PNG-only jobs intentionally have no GLB.
- **Export rejects an object:** the object must be a visible mesh owned by the
  active blueprint. Factory and unrelated scene objects are intentionally
  excluded.
- **Viewer says metadata unavailable:** run the API on port 8000 and the Vite
  viewer on port 5173 so the configured `/api` proxy can resolve.
- **Viewer rejects the route:** use `/art_<32 lowercase hex characters>`.
  Remote URLs, absolute paths, and query-supplied model URLs are unsupported.
- **Range response is 416:** send a single valid inclusive byte range within
  the artifact size.

# Web Studio

- **API offline:** start Uvicorn on port 8000; Studio polling reconnects.
- **Progress says delayed:** SSE disconnected. The job remains usable through
  polling and automatically reconnects.
- **Confirmation disappeared:** the job left the pending state; refresh the
  job record instead of resubmitting approval.
- **GLB unavailable:** the revision may be PNG-only or export may have failed.
  The Revision page falls back to its PNG.
- **Follow-up rejected:** ensure the selected parent revision belongs to the
  current project.
# Geometry generation

If geometry planning fails before Blender, inspect the geometry specification
and plan artifacts for skeleton references or configured complexity limits. If
Blender reports an ownership error, confirm that plan, job, revision, and
component IDs all match the active job. Do not bypass ownership checks.
# Video encoding

The validated Blender build may not expose its built-in FFmpeg format. In that
case the controlled renderer discovers local `ffmpeg` and invokes only its
fixed H.264 adapter. Confirm `ffmpeg` and `ffprobe` are on PATH. Models cannot
choose executables or codec arguments. Partial videos and temporary frames are
cleaned after failures.
