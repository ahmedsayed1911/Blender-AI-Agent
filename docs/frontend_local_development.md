# Frontend local development

```powershell
.\scripts\dev_backend.ps1
cd web_studio
npm install
npm run dev
npm run test
npm run build
```

`scripts/dev_backend.ps1` sets the planner, the three vision roles, and the
Blender bridge timeout, so the demo does not depend on remembering hidden
environment variables. It overrides local development only; the
backward-compatible defaults in `core/config.py` are unchanged. Override any
of them with parameters, e.g. `.\scripts\dev_backend.ps1 -Port 8010`.

The equivalent manual form is:

```powershell
$env:BAA_PLANNING_MODEL = "qwen3-coder-next:latest"
$env:BAA_VISION_CRITIC_MODEL = "qwen3-vl:8b"
$env:BAA_VISION_COMPARATOR_MODEL = "qwen3-vl:8b"
$env:BAA_VISION_FINAL_AUDIT_MODEL = "qwen3-vl:32b"
$env:BAA_BLENDER_TIMEOUT = "900"
python -m uvicorn web_backend.app:create_app --factory --host 127.0.0.1 --port 8000
```

Both settings are required for jobs that request video:

- The vision role variables: without them every critique routes to
  `qwen3-vl:32b` and jobs fail at visual review with
  `VISION_INFERENCE_TIMEOUT`. See [vision_feedback.md](vision_feedback.md).
- `BAA_BLENDER_TIMEOUT`: the 120s default is a per-call socket timeout, and
  `render_video` renders every frame inside one call. A multi-second clip of a
  30+ object subject exceeds it and fails with
  `Blender bridge timed out after 120.0s` at the `video_render` stage.

The backend runs without `--reload`, so restart it after changing Python code.
On Windows use `npm.cmd` if a stale `C:\Windows\System32\npm` PATH entry makes
`npm` open a "Select an app" dialog.

The default API URL is same-origin and Vite proxies `/api` and `/health` to
`127.0.0.1:8000`. A trusted development deployment may set
`VITE_API_BASE_URL`; never put filesystem paths or model URLs in it.

The production build is emitted to `web_studio/dist`. Cloud deployment,
authentication, and billing are outside this milestone.

