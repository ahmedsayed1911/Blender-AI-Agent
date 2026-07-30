# Controlled GLB export

GLB is optional. A job exports it only when `requested_outputs` contains
`glb_model`. `export_glb` is a confirmed, output-only MCP Tool. It accepts a
safe filename stem and an explicit list of objects owned by the active
blueprint. Cameras, lights, animation, arbitrary exporter options, absolute
paths, extensions, UNC paths, and traversal are rejected.

Blender temporarily selects only approved visible mesh objects, exports one
GLB beneath `BAA_MODEL_EXPORT_DIR` (default `artifacts/exports`), then restores
selection and the active object. It does not save the blend file or preferences.
The generated GLB is checked for its `glTF` header, version, declared length,
JSON chunk, nodes, meshes, size, bounds, and SHA-256 before artifact
registration.

The revision artifact store owns the durable copy. Public clients receive an
artifact ID and API URL, never the staging filesystem path.

## Validation

```powershell
& "<BLENDER_EXE>" --background --factory-startup --python tests/blender/validate_glb_export.py
python -m pytest tests/unit/test_glb_export.py -q
```

