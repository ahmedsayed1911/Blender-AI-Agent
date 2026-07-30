# Video Artifacts

The baseline output is silent MP4/H.264. Blender renders controlled PNG frames
beneath the configured artifact root; a trusted server-side FFmpeg adapter uses
a fixed argument list to encode them. The model supplies neither a path nor
codec arguments. Partial videos and temporary frames are removed on failure.

Each completed video records dimensions, FPS, frame count, duration, byte size,
codec, container, MIME type, and SHA-256. The revision also receives a poster
thumbnail, animation plan JSON, and sanitized animation metadata JSON.

The API addresses every file by stable artifact ID, serves `video/mp4`, supports
ETag/immutable caching and byte ranges, and never returns the local storage
path. Use `GET /api/v1/revisions/{revision_id}/videos` to discover revision
videos and the existing artifact download endpoint to stream one.
