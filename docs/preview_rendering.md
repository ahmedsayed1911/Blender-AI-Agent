# Safe Preview Rendering

Semantic plans frame all generated furniture and decor on an open room side
using `frame_camera_on_objects`; the LLM does not calculate Euler angles.

Phase 2 produces one still PNG through the allow-listed `render_preview` Tool.
It does not expose Blender render scripts or filesystem paths to the model.

## Usage

```powershell
python run_design_demo.py \
  "Create and render a polished simple modern room" \
  --yes --render-preview
```

Without `--yes`, the grouped plan is displayed and exact `y`/`yes`
confirmation is required. The file-output step is shown separately.

## Engine and limits

- Public engine: `BLENDER_EEVEE_NEXT` only
- Output: PNG still image only
- Default output root: `artifacts/previews/`
- Resolution: 64–2048 per dimension by default
- Samples: 1–128 by default
- Timeout: 120 seconds by default

Configure limits using `BAA_RENDER_TIMEOUT`, `BAA_RENDER_MAX_WIDTH`,
`BAA_RENDER_MAX_HEIGHT`, `BAA_RENDER_MAX_SAMPLES`, and `BAA_RENDER_ENGINE`.
`BAA_PREVIEW_OUTPUT_DIR` must remain a project-relative path.

The model supplies only a sanitized stem such as `modern_room_preview`.
Separators, traversal, drive prefixes, extensions, UNC paths, and absolute
paths are rejected. Existing output is replaced only when `overwrite=true`.

## Camera framing and validation

`frame_camera_on_objects` computes the selected objects' combined world-space
bounding box, places a named camera at a safe fitted distance, and aims it at
the bounds center. The optional direction is a validated vector, never a
model-generated Euler rotation. Hidden and missing objects are rejected.

Blender verifies the output exists, is non-empty, has a PNG signature, and
matches configured dimensions. It also reads the rendered pixels and rejects
near-uniform or world-background-only output using luminance deviation and the
percentage of pixels meaningfully different from the corner-derived
background. The external executor requires these content statistics in
addition to expected objects, lights, camera, and pre-existing objects.

Pixel diagnostics also report blank-space percentage, lower/center/side content
distribution, and top/center/bottom edge density. These are deterministic
composition diagnostics, not aesthetic or vision-model judgments.

`diagnostic_mode=true` temporarily uses a neutral world color and a strong
camera-positioned test light. Both overrides are removed after the render,
including on failure; this mode is for diagnosis rather than final output.

Incomplete or zero-byte files are removed on failure. A rendering-only failure
does not roll back an otherwise successful scene. Scene mutation failures use
the existing verified identity-tracked compensation transaction.

This phase provides deterministic **render integrity and visual-content
validation**, not AI visual critique or a claim about aesthetic quality.

No animation, Cycles device configuration, arbitrary engines, arbitrary file
writing, external assets, node graphs, or external viewers are supported.
