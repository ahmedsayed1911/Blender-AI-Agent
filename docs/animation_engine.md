# Controlled Animation Engine

Milestone 12 adds preset-based object animation and safe video artifacts:

`GenerationBlueprint -> AnimationSpecification -> AnimationPlan -> confirmed
MCP Tools -> owned Blender Actions -> controlled PNG frames -> trusted ffmpeg
adapter -> MP4 artifact`

Four presets are allowlisted: `turntable_360`, `camera_orbit`,
`product_reveal`, and `creature_idle`. Creature idle is deliberately limited
object-level motion; it has no rigging, skinning, deformation, or locomotion.

Public Tools never accept keyframes, data paths, F-curves, drivers,
expressions, scripts, codec arguments, or output paths. Targets must carry
matching plan and revision ownership. Generated Actions record plan, job,
revision, preset, and component identity and participate in rollback.

MP4 output is constrained beneath `BAA_VIDEO_OUTPUT_DIR`. Blender renders
controlled PNG frames and the server invokes the discovered trusted `ffmpeg`
using a fixed H.264 argument list. Models cannot provide commands or arguments.
Temporary frames and partial videos are removed on failure.

Animation jobs retain PNG and GLB outputs and add MP4, poster thumbnail,
animation plan JSON, and sanitized metadata JSON. The API serves immutable
artifacts with ETags and byte ranges. Web Studio shows the interactive GLB and
a separate HTML5 player.

Validation covers ownership, loop-compatible poses, frame range, H.264/MP4
structure, dimensions, FPS, frame count, file size, SHA-256, and factory-object
preservation. This is deterministic motion integrity, not artistic judgment.

Focused operational references:

- [Turntable and camera orbit](turntable_animation.md)
- [Controlled creature idle](creature_idle_animation.md)
- [Video artifacts and API delivery](video_artifacts.md)
- [Browser playback and motion integrity](browser_video_playback.md)
