"""Bounded clip sequencing.

Several semantic clips are laid end to end on one timeline, so a demo can run
idle -> anticipation -> action -> follow-through -> walk -> settle without any
one clip having to describe the whole performance.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import MAX_CLIP_FRAMES, MotionClipSpecification


@dataclass(frozen=True, slots=True)
class SequenceEntry:
    clip: MotionClipSpecification
    frame_start: int
    frame_end: int

    @property
    def label(self) -> str:
        return self.clip.clip_id


@dataclass(frozen=True, slots=True)
class MotionSequence:
    sequence_id: str
    fps: int
    entries: tuple[SequenceEntry, ...]

    @property
    def frame_start(self) -> int:
        return min(entry.frame_start for entry in self.entries)

    @property
    def frame_end(self) -> int:
        return max(entry.frame_end for entry in self.entries)

    @property
    def frame_count(self) -> int:
        return self.frame_end - self.frame_start + 1

    @property
    def duration_seconds(self) -> float:
        return round(self.frame_count / self.fps, 4)

    def describe(self) -> tuple[str, ...]:
        return tuple(
            f"{entry.frame_start}-{entry.frame_end}: {entry.label}"
            for entry in self.entries
        )


def sequence_clips(
    clips: tuple[MotionClipSpecification, ...], *, sequence_id: str,
    frame_start: int = 1, gap: int = 0,
) -> MotionSequence:
    """Lay clips end to end, renumbering each onto the shared timeline."""
    if not clips:
        raise ValueError("a sequence needs at least one clip")
    fps = clips[0].fps
    if any(clip.fps != fps for clip in clips):
        raise ValueError("sequenced clips must share one frame rate")

    entries: list[SequenceEntry] = []
    cursor = frame_start
    for clip in clips:
        length = clip.frame_count
        placed = MotionClipSpecification(
            clip_id=clip.clip_id, subject_family=clip.subject_family,
            frame_start=cursor, frame_end=cursor + length - 1, fps=clip.fps,
            channels=clip.channels, chains=clip.chains, root=clip.root,
            contacts=clip.contacts, phases=clip.phases,
            secondary=clip.secondary, loop=clip.loop, style_id=clip.style_id,
            camera_orbit_degrees=clip.camera_orbit_degrees,
            description=clip.description, notes=clip.notes,
        )
        entries.append(SequenceEntry(placed, cursor, cursor + length - 1))
        cursor += length + gap

    total = entries[-1].frame_end - frame_start + 1
    if total > MAX_CLIP_FRAMES:
        raise ValueError(
            f"sequence spans {total} frames, above the {MAX_CLIP_FRAMES} ceiling"
        )
    return MotionSequence(sequence_id=sequence_id, fps=fps, entries=tuple(entries))
