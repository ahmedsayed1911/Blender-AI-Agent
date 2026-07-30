"""Pure deterministic camera-space projection and candidate scoring."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from math import radians, sin, sqrt, tan

from core.design_models import Vector3
from .models import ComponentInstance


@dataclass(frozen=True, slots=True)
class ScreenRect:
    left: float
    right: float
    bottom: float
    top: float
    depth: float

    @property
    def area(self) -> float:
        return max(0.0, self.right-self.left) * max(0.0, self.top-self.bottom)


@dataclass(frozen=True, slots=True)
class CameraEvaluation:
    name: str
    view_direction: Vector3
    score: float
    screen_percentages: dict[str, float]
    occlusion_ratios: dict[str, float]
    failed_rules: tuple[str, ...]


CANDIDATES: dict[str, Vector3] = {
    "centered_open_side": (0.0, 1.0, -0.48),
    "front_left": (0.62, 1.0, -0.52),
    "front_right": (-0.62, 1.0, -0.52),
    "elevated_left": (0.78, 1.0, -0.68),
    "elevated_right": (-0.78, 1.0, -0.68),
}


def _normalize(value):
    length = sqrt(sum(v*v for v in value))
    if length <= 1e-9:
        raise ValueError("Camera direction cannot be zero")
    return tuple(v/length for v in value)


def _cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2],
            a[0]*b[1]-a[1]*b[0])


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _corners(component: ComponentInstance):
    x, y, _ = component.location
    w, d, h = component.dimensions
    z0 = -.1 if component.component_type == "floor" else 0.0
    return list(product((x-w/2, x+w/2), (y-d/2, y+d/2), (z0, h)))


def project_component(
    component: ComponentInstance, camera_location: Vector3,
    target: Vector3, *, fov_degrees: float = 52.0,
) -> ScreenRect | None:
    forward = _normalize(tuple(target[i]-camera_location[i] for i in range(3)))
    right = _normalize(_cross(forward, (0.0, 0.0, 1.0)))
    up = _cross(right, forward)
    half = tan(radians(fov_degrees)/2)
    projected = []
    for point in _corners(component):
        relative = tuple(point[i]-camera_location[i] for i in range(3))
        depth = _dot(relative, forward)
        if depth <= .01:
            continue
        projected.append((
            .5 + _dot(relative, right)/(2*depth*half),
            .5 + _dot(relative, up)/(2*depth*half),
            depth,
        ))
    if not projected:
        return None
    return ScreenRect(
        max(0, min(p[0] for p in projected)),
        min(1, max(p[0] for p in projected)),
        max(0, min(p[1] for p in projected)),
        min(1, max(p[1] for p in projected)),
        sum(p[2] for p in projected)/len(projected),
    )


def overlap_ratio(subject: ScreenRect, foreground: ScreenRect) -> float:
    if foreground.depth >= subject.depth or subject.area <= 1e-9:
        return 0.0
    overlap = max(0, min(subject.right, foreground.right)
                  - max(subject.left, foreground.left)) * max(
        0, min(subject.top, foreground.top)-max(subject.bottom, foreground.bottom)
    )
    return min(1.0, overlap/subject.area)


def evaluate_candidate(
    name: str, direction: Vector3, components: tuple[ComponentInstance, ...],
    primary_types: set[str],
) -> CameraEvaluation:
    subjects = tuple(c for c in components if c.component_type not in {
        "floor", "wall", "floor_lamp", "ceiling_light", "camera_rig",
    })
    if not subjects:
        raise ValueError("No semantic subjects to frame")
    xmin = min(c.bounding_box[0] for c in subjects)
    xmax = max(c.bounding_box[1] for c in subjects)
    ymin = min(c.bounding_box[2] for c in subjects)
    ymax = max(c.bounding_box[3] for c in subjects)
    max_height = max(c.dimensions[2] for c in subjects)
    target = ((xmin+xmax)/2, (ymin+ymax)/2, max_height*.45)
    radius = sqrt(((xmax-xmin)/2)**2 + ((ymax-ymin)/2)**2
                  + (max_height/2)**2)
    unit = _normalize(direction)
    distance = max(5.0, radius*1.25/sin(radians(26)))
    camera = tuple(target[i]-unit[i]*distance for i in range(3))
    rects = {
        c.instance_id: project_component(c, camera, target) for c in subjects
    }
    screen = {key: (rect.area*100 if rect else 0) for key, rect in rects.items()}
    occlusion: dict[str, float] = {}
    failed: list[str] = []
    for component in subjects:
        rect = rects[component.instance_id]
        if rect is None:
            occlusion[component.instance_id] = 1.0
            failed.append(f"{component.name} is outside the camera frame")
            continue
        ratio = max((
            overlap_ratio(rect, other)
            for key, other in rects.items()
            if key != component.instance_id and other is not None
            and next(item for item in subjects if item.instance_id == key)
            .dimensions[2] > .15
        ), default=0.0)
        occlusion[component.instance_id] = ratio
        minimum_coverage = 1.5 if component.component_type == "chair" else 2.0
        if component.component_type in primary_types \
                and screen[component.instance_id] < minimum_coverage:
            failed.append(f"{component.name} has insufficient screen coverage")
        if component.component_type in primary_types and ratio > .45:
            failed.append(f"{component.name} is heavily occluded")
        if component.component_type not in primary_types \
                and screen[component.instance_id] > 28:
            failed.append(f"{component.name} dominates the foreground")
    visibility = sum(min(100, value*12) for value in screen.values()) \
        / max(1, len(screen))
    occlusion_score = max(0, 100-100*sum(occlusion.values())/len(occlusion))
    dominance = max(0, 100-max(screen.values(), default=0)*2.5)
    balance = max(0, 100-abs(
        sum((rect.left+rect.right)/2 for rect in rects.values() if rect)
        / max(1, sum(rect is not None for rect in rects.values()))-.5
    )*120)
    score = .35*visibility + .35*occlusion_score + .2*dominance + .1*balance
    if failed:
        score = min(score, 74)
    return CameraEvaluation(
        name, direction, score, screen, occlusion, tuple(failed)
    )


def select_camera_candidate(
    components: tuple[ComponentInstance, ...], primary_types: set[str],
) -> tuple[CameraEvaluation, tuple[CameraEvaluation, ...]]:
    evaluations = tuple(
        evaluate_candidate(name, direction, components, primary_types)
        for name, direction in CANDIDATES.items()
    )
    return max(evaluations, key=lambda item: item.score), evaluations
