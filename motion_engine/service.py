"""Plan semantic motion for an already-refined subject.

One entry point shared by the worker and the Blender validators so an API job
and a local acceptance run produce the same clip for the same request.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from reference_engine.models import NEUTRAL_STYLE, MotionStyleSpecification, StyleLevel

from .catalog import resolve_clip
from .clips import (
    build_arm_action, build_idle, build_reference_action, build_walk,
    build_wing_flap,
)
from .models import BakedMotion, MotionClipSpecification, MotionValidationReport
from .presentation import (
    build_architecture_cinematic, build_prop_cinematic, build_vehicle_flight,
)
from .repair import repair_locomotion
from .sampler import bake_clip
from .validation import validate_motion

STYLE_PATH = Path("artifacts") / "reference" / "reference_style.json"


def load_style(name: str = "reference", *, root: Path | None = None):
    """The reference-derived style, falling back to the neutral one."""
    if name == "neutral":
        return NEUTRAL_STYLE
    path = (root or Path.cwd()) / STYLE_PATH
    if not path.is_file():
        return NEUTRAL_STYLE
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("energy", "camera_pacing"):
        data[key] = StyleLevel(str(data[key]).split(".")[-1].lower())
    data["notes"] = tuple(data.get("notes", ()))
    return MotionStyleSpecification(**data)


@dataclass(frozen=True, slots=True)
class MotionPlan:
    clip: MotionClipSpecification
    baked: BakedMotion
    report: MotionValidationReport
    repair: dict
    component_objects: dict[str, list[str]]

    def summary(self) -> dict:
        """Public, path-free description for artifacts and the Web Studio."""
        return {
            "clip": self.clip.clip_id,
            "style": self.clip.style_id,
            "frame_start": self.clip.frame_start,
            "frame_end": self.clip.frame_end,
            "fps": self.clip.fps,
            "duration_seconds": self.clip.duration_seconds,
            "driven_regions": list(self.clip.driven_regions),
            "phases": [
                {
                    "kind": phase.kind.value,
                    "start": phase.start_time, "end": phase.end_time,
                    "interpolation": phase.interpolation.value,
                }
                for phase in self.clip.phases
            ],
            "contacts": [
                {
                    "label": contact.label, "side": contact.side,
                    "start": contact.start_time, "end": contact.end_time,
                }
                for contact in self.clip.contacts
            ],
            "validation": {
                "valid": self.report.valid,
                "driven_objects": self.report.driven_objects,
                "error_count": self.report.error_count,
                "wing_asymmetry": self.report.wing_asymmetry,
                "warnings": list(self.report.warnings),
            },
            "contact_metrics": [asdict(m) for m in self.report.contact_metrics],
            "smoothness": [
                asdict(m) for m in sorted(
                    self.report.smoothness,
                    key=lambda m: -m.peak_angular_velocity,
                )[:8]
            ],
            "repair": self.repair,
            "description": self.clip.description,
            "notes": list(self.clip.notes),
        }


def component_object_map(geometry_plan) -> dict[str, list[str]]:
    """component_id -> every owned object refinement produced for it."""
    mapping: dict[str, list[str]] = {}
    for operation in geometry_plan.operations:
        mapping.setdefault(operation.component_id, []).append(
            operation.arguments["name"]
        )
    return mapping


def build_clip(
    kind: str, articulation, style, *, fps: int, frames: int | None = None,
    family: str = "creature",
) -> MotionClipSpecification:
    """Construct one semantic clip by name."""
    extra = {"frame_count": frames} if frames else {}
    if kind == "wing_flap":
        return build_wing_flap(articulation, style=style, fps=fps, **extra)
    if kind == "walk":
        return build_walk(articulation, style=style, fps=fps, family=family,
                          **extra)
    if kind == "reference_action":
        return build_reference_action(articulation, style=style, fps=fps,
                                      **extra)
    if kind == "idle":
        return build_idle(articulation, style=style, fps=fps, **extra)
    if kind in ("wave", "point"):
        return build_arm_action(articulation, action=kind, style=style,
                                fps=fps, **extra)
    if kind == "flight":
        return build_vehicle_flight(articulation, style=style, fps=fps, **extra)
    if kind in ("cinematic_reveal", "floating_turn", "action_sweep"):
        return build_prop_cinematic(articulation, style=style, fps=fps,
                                    variant=kind, **extra)
    if kind == "cinematic":
        return build_architecture_cinematic(articulation, style=style, fps=fps,
                                            **extra)
    raise ValueError(f"Unsupported motion clip: {kind}")


def plan_motion(
    *, articulation, nodes, geometry_plan, family: str, requested_clip: str,
    style_name: str = "reference", fps: int = 24, frames: int | None = None,
    style_root: Path | None = None,
) -> MotionPlan:
    """Resolve, build, repair, bake and validate a clip for one subject."""
    style = load_style(style_name, root=style_root)
    clip_name = resolve_clip(family, requested_clip, articulation.regions)
    clip = build_clip(
        clip_name, articulation, style, fps=fps, frames=frames, family=family,
    )

    component_objects = component_object_map(geometry_plan)
    primary = {
        component_id: names[0]
        for component_id, names in component_objects.items() if names
    }
    locations = {node.component_id: tuple(node.location) for node in nodes}
    parents = {node.component_id: node.parent_id for node in nodes}

    repair: dict = {"applied": False, "reason": "not a locomotion clip"}
    if clip.contacts:
        clip, repair = repair_locomotion(
            clip, articulation, object_names=primary,
            member_locations=locations,
        )

    baked = bake_clip(
        clip, articulation, object_names=primary,
        member_locations=locations, component_parents=parents,
    )
    report = validate_motion(clip, baked, articulation)
    return MotionPlan(
        clip=clip, baked=baked, report=report, repair=repair,
        component_objects=component_objects,
    )


def expand_to_owned_objects(baked: BakedMotion, component_objects) -> BakedMotion:
    """Copy each component's transform onto every object it produced.

    Refinement emits a primary form plus secondary and detail forms per
    component; they must all move together or the subject comes apart.
    """
    from .models import ObjectTransformTrack

    by_name = {track.object_name: track for track in baked.tracks}
    tracks, positions = [], dict(baked.object_positions)
    for names in component_objects.values():
        if not names:
            continue
        source = by_name.get(names[0])
        if source is None:
            continue
        for name in names:
            tracks.append(ObjectTransformTrack(
                object_name=name, frames=source.frames,
                locations=source.locations,
                rotations_degrees=source.rotations_degrees,
                interpolation=source.interpolation,
            ))
            positions.setdefault(name, positions.get(source.object_name, ()))
    return BakedMotion(
        clip_id=baked.clip_id, frame_start=baked.frame_start,
        frame_end=baked.frame_end, fps=baked.fps, tracks=tuple(tracks),
        joint_series=baked.joint_series, object_positions=positions,
        contact_series=baked.contact_series, root_series=baked.root_series,
    )
