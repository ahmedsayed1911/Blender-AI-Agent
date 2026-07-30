# Model artifact API

Create a job with:

```json
{
  "requested_outputs": ["png_preview", "glb_model", "json_metadata"]
}
```

After completion, use only returned opaque IDs:

- `GET /api/v1/artifacts/{artifact_id}` — public-safe record
- `GET /api/v1/artifacts/{artifact_id}/download` — GLB bytes
- `GET /api/v1/artifacts/{artifact_id}/model-metadata` — parsed metadata
- `GET /api/v1/revisions/{revision_id}/model` — preferred GLB record

GLB responses use `model/gltf-binary`, an SHA-256 ETag, immutable cache
headers, and single byte ranges. `If-None-Match` returns 304. Invalid or
unsatisfiable ranges return 416. Raw filesystem paths are not accepted.

