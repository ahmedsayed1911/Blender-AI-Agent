"""Which motion each kind of subject can actually perform.

One source of truth shared by the API, the worker and the Web Studio, so a
client cannot offer a clip the subject has no articulation for -- a castle is
never offered a walk.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class MotionMode(str, Enum):
    AUTO = "auto"
    IDLE = "idle"
    WALK = "walk"
    ACTION = "action"
    FLY = "fly"
    CINEMATIC = "cinematic"


@dataclass(frozen=True, slots=True)
class ClipCapability:
    clip: str
    mode: MotionMode
    label: str
    # Articulation regions the clip cannot be built without.
    required_regions: tuple[str, ...]
    default_frames: int
    description: str


CLIPS: tuple[ClipCapability, ...] = (
    ClipCapability("idle", MotionMode.IDLE, "Idle", (), 48,
                   "Breathing and quiet drift."),
    ClipCapability("walk", MotionMode.WALK, "Walk", ("hip", "knee"), 96,
                   "Contact-aware walk driven from hips, knees and ankles."),
    ClipCapability("wing_flap", MotionMode.FLY, "Wing Flap",
                   ("wing_root", "wing_arm"), 72,
                   "Multi-joint wing beat with lagging arm and tips."),
    ClipCapability("reference_action", MotionMode.ACTION, "Reference Action",
                   ("root",), 120,
                   "Body-led sweep with long-chain follow-through."),
    ClipCapability("wave", MotionMode.ACTION, "Wave",
                   ("shoulder", "elbow"), 72,
                   "Shoulder lifts, elbow waves, opposite arm answers."),
    ClipCapability("point", MotionMode.ACTION, "Point",
                   ("shoulder", "elbow"), 72,
                   "Shoulder places, elbow extends, head tracks."),
    ClipCapability("flight", MotionMode.FLY, "Flight", ("root",), 144,
                   "Start, hover, accelerate, bank, decelerate, land."),
    ClipCapability("cinematic_reveal", MotionMode.CINEMATIC, "Reveal",
                   ("root",), 96, "Rising, turning presentation."),
    ClipCapability("floating_turn", MotionMode.CINEMATIC, "Floating Turn",
                   ("root",), 96, "Slow half turn."),
    ClipCapability("action_sweep", MotionMode.CINEMATIC, "Sweep",
                   ("root",), 96, "Wind-up, cut, overshoot and recover."),
    ClipCapability("cinematic", MotionMode.CINEMATIC, "Cinematic",
                   ("root",), 120, "Camera presentation of a structure."),
)

# Which clips suit each family, in the order a client should offer them. A
# clip still has to pass the region check before it is offered.
FAMILY_CLIPS: dict[str, tuple[str, ...]] = {
    "creature": ("idle", "walk", "wing_flap", "reference_action"),
    "mechanical_figure": ("idle", "walk", "wave", "point", "reference_action"),
    "vehicle": ("flight", "cinematic_reveal", "floating_turn"),
    "bladed_tool": ("cinematic_reveal", "floating_turn", "action_sweep"),
    "architecture": ("cinematic",),
    "product": ("cinematic_reveal", "floating_turn"),
    "container": ("cinematic_reveal", "floating_turn"),
}

# What "auto" picks: the most representative clip for the family.
FAMILY_DEFAULT: dict[str, str] = {
    "creature": "wing_flap",
    "mechanical_figure": "walk",
    "vehicle": "flight",
    "bladed_tool": "cinematic_reveal",
    "architecture": "cinematic",
    "product": "cinematic_reveal",
    "container": "cinematic_reveal",
}

BY_NAME = {capability.clip: capability for capability in CLIPS}
CLIP_NAMES = tuple(BY_NAME)
MOTION_STYLES = ("reference", "neutral")


def available_clips(family: str, regions=()) -> tuple[ClipCapability, ...]:
    """Clips this subject can perform, given the regions it actually has."""
    present = set(regions)
    offered = FAMILY_CLIPS.get(family, ("cinematic_reveal",))
    return tuple(
        BY_NAME[name] for name in offered
        if name in BY_NAME
        and set(BY_NAME[name].required_regions) <= present
    )


def resolve_clip(family: str, requested: str, regions=()) -> str:
    """Pick the clip to build, falling back only to something supported."""
    capabilities = available_clips(family, regions)
    names = [capability.clip for capability in capabilities]
    if requested and requested != "auto":
        if requested in names:
            return requested
        raise ValueError(
            f"{family} cannot perform '{requested}'; supported: {names}"
        )
    preferred = FAMILY_DEFAULT.get(family)
    if preferred in names:
        return preferred
    if names:
        return names[0]
    raise ValueError(f"{family} has no supported motion clips")


def catalog_payload() -> dict:
    """Public, path-free description of every clip, for API and UI clients."""
    return {
        "modes": [mode.value for mode in MotionMode],
        "styles": list(MOTION_STYLES),
        "clips": [
            {
                "clip": capability.clip, "mode": capability.mode.value,
                "label": capability.label,
                "required_regions": list(capability.required_regions),
                "default_frames": capability.default_frames,
                "description": capability.description,
            }
            for capability in CLIPS
        ],
        "families": {
            family: list(clips) for family, clips in FAMILY_CLIPS.items()
        },
        "defaults": dict(FAMILY_DEFAULT),
    }
