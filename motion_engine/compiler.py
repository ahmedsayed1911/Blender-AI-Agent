"""Compile baked semantic motion into controlled Tool operations.

The only animation surface this reaches is ``apply_semantic_motion``, whose
schema accepts explicit numbers for two fixed channels. Nothing here can emit
a data path, an F-curve handle, a driver, a constraint or a script.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .models import BakedMotion, Interpolation

# Tracks per Tool call. The bridge reads a single newline-delimited JSON
# message, so a whole 44-part clip in one payload is needlessly large.
TRACKS_PER_CALL = 12


@dataclass(frozen=True, slots=True)
class MotionOperation:
    operation_id: str
    tool_name: str
    arguments: dict[str, Any]


def compile_motion_operations(
    baked: BakedMotion, *, plan_id: str, job_id: str, revision_id: str,
    interpolation: Interpolation = Interpolation.LINEAR,
    tracks_per_call: int = TRACKS_PER_CALL,
) -> tuple[MotionOperation, ...]:
    """Batch the baked tracks into validated Tool calls."""
    mode = (
        "linear" if interpolation is Interpolation.LINEAR else "ease_in_out"
    )
    operations: list[MotionOperation] = []
    batch: list[dict[str, Any]] = []

    def flush() -> None:
        if not batch:
            return
        operations.append(MotionOperation(
            operation_id=f"motion_{len(operations) + 1:03d}",
            tool_name="apply_semantic_motion",
            arguments={
                "plan_id": plan_id, "job_id": job_id,
                "revision_id": revision_id, "clip_id": baked.clip_id,
                "tracks": list(batch),
                "frame_start": baked.frame_start,
                "frame_end": baked.frame_end, "fps": baked.fps,
                "interpolation": mode,
            },
        ))
        batch.clear()

    for track in baked.tracks:
        batch.append({
            "object_name": track.object_name,
            "frames": [int(frame) for frame in track.frames],
            "locations": [
                [round(float(axis), 6) for axis in value]
                for value in track.locations
            ],
            "rotations_degrees": [
                [round(float(axis), 4) for axis in value]
                for value in track.rotations_degrees
            ],
        })
        if len(batch) >= max(1, tracks_per_call):
            flush()
    flush()
    return tuple(operations)


def compile_video_operation(
    baked: BakedMotion, *, output_name: str, width: int = 640,
    height: int = 640, quality: str = "medium",
) -> MotionOperation:
    """The existing controlled video Tool: no FFmpeg arguments are exposed."""
    return MotionOperation(
        operation_id="motion_render",
        tool_name="render_video",
        arguments={
            "output_name": output_name, "container": "MP4",
            "width": width, "height": height, "quality": quality,
            "overwrite": True,
        },
    )
