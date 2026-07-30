# Vision feedback loop

`vision_engine` is a read-only multimodal boundary. It sends a controlled PNG
and strict JSON schema to `qwen3-vl:32b` through Ollama. It has no ToolRegistry,
MCP client, Blender adapter, or mutation capability.

The canonical `VisualCritique` covers visibility, camera, composition,
lighting, proportions, silhouette, occlusion, disconnected components,
floating objects, clipping, empty-frame percentage, and object coverage.

Repairs are a separate boundary. Any Coder-generated repair plan must pass the
existing DesignPlan schema plus `RepairRequest` ownership and allowlist checks,
then normal confirmation, MCP execution, transaction, and rollback.

Configuration:

- `BAA_VISION_MODEL=qwen3-vl:32b`
- `BAA_VISION_TIMEOUT=900`
- `BAA_VISION_MAX_ITERATIONS=2`
- `BAA_VISION_IMPROVEMENT_THRESHOLD=3`

## Role-based routing (required for the web backend)

The per-role model variables default to empty, which deliberately falls back
to `BAA_VISION_MODEL` for backward compatibility. On this workstation that
fallback means `qwen3-vl:32b` performs every critique, which is slow enough to
exceed `BAA_VISION_INFERENCE_TIMEOUT` (900s) and fail a web job with
`VISION_INFERENCE_TIMEOUT` at the visual-review stage.

Set the stabilized roles explicitly before starting the backend:

```powershell
$env:BAA_VISION_CRITIC_MODEL = "qwen3-vl:8b"
$env:BAA_VISION_COMPARATOR_MODEL = "qwen3-vl:8b"
$env:BAA_VISION_FINAL_AUDIT_MODEL = "qwen3-vl:32b"
python -m uvicorn web_backend.app:create_app --factory --host 127.0.0.1 --port 8000
```

The fast 8B model handles critique and before/after comparison; the 32B model
is reserved for final audit. Without these, the routing silently degrades to
the slow configuration.

Run one serial critique:

```powershell
python run_vision_demo.py artifacts/previews/modern-desk-lamp.png "desk lamp"
```

Ollama vision inference should be run serially on the current workstation.
