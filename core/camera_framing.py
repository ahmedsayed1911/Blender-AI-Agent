"""Dependency-free deterministic camera framing calculations."""

from __future__ import annotations

from itertools import product
from math import atan, isfinite, pi, sin, sqrt, tan
from typing import Iterable, Sequence

from core.design_models import Vector3


def combined_bounds(points_by_object: Iterable[Iterable[Sequence[float]]]
                    ) -> tuple[Vector3, Vector3]:
    points = [tuple(float(v) for v in point)
              for group in points_by_object for point in group]
    if not points or any(len(point) != 3 or not all(map(isfinite, point))
                         for point in points):
        raise ValueError("World-space bounding boxes must contain finite 3D points")
    low = tuple(min(point[i] for point in points) for i in range(3))
    high = tuple(max(point[i] for point in points) for i in range(3))
    if sqrt(sum((high[i] - low[i]) ** 2 for i in range(3))) <= 1e-9:
        raise ValueError("Combined bounding box has zero size")
    return low, high  # type: ignore[return-value]


def bounding_box_corners(low: Vector3, high: Vector3) -> tuple[Vector3, ...]:
    return tuple(product(*zip(low, high)))  # type: ignore[return-value]


def rendered_fov(lens_angle_radians: float, sensor_fit: str,
                 aspect_ratio: float) -> tuple[float, float]:
    """The horizontal and vertical field of view actually rendered.

    A camera's ``angle`` describes the sensor axis it is fitted to; the other
    axis follows from the image aspect ratio. Under the default AUTO fit that
    is the image's *larger* axis, so a square render has a square field of
    view. Reading a vertical FOV off the 36x24 sensor instead understates it
    and parks the camera far too far back, which is what left presentation
    renders swimming in empty space.
    """
    if not 0 < lens_angle_radians < pi:
        raise ValueError("Camera field of view is invalid")
    if not isfinite(aspect_ratio) or aspect_ratio <= 0:
        raise ValueError("aspect_ratio must be positive and finite")
    half = tan(lens_angle_radians / 2)
    fit = (sensor_fit or "AUTO").upper()
    if fit == "AUTO":
        fit = "HORIZONTAL" if aspect_ratio >= 1.0 else "VERTICAL"
    if fit == "HORIZONTAL":
        return lens_angle_radians, 2 * atan(half / aspect_ratio)
    return 2 * atan(half * aspect_ratio), lens_angle_radians


def _normalize(vector: Sequence[float]) -> Vector3:
    length = sqrt(sum(value * value for value in vector))
    if length <= 1e-9:
        raise ValueError("view_direction cannot be zero")
    return tuple(value / length for value in vector)  # type: ignore[return-value]


def _cross(a: Sequence[float], b: Sequence[float]) -> Vector3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def fit_distance_for_view(
    low: Vector3, high: Vector3, view_direction: Sequence[float],
    horizontal_fov_radians: float, vertical_fov_radians: float, margin: float,
    points: Iterable[Sequence[float]] | None = None,
) -> tuple[Vector3, float, float]:
    """Distance that fits the subject's *projected* extent from one viewpoint.

    Fitting the bounding sphere is safe but loose: the sphere around an
    elongated subject -- a sword, a wingspan -- is far larger than anything
    the camera actually sees, so the subject ends up swimming in empty frame.
    Projecting points onto the camera's own axes measures what is really on
    screen and fits that instead.

    ``points`` are world-space points to fit, normally every object's bounding
    box corners. Without them the axis-aligned box's own corners are used,
    which is looser: the corner of the box around a spread wingspan is empty
    space, so it binds the fit while nothing is drawn there.

    Returns the aim point, the bounding-sphere radius (retained for clip-plane
    decisions) and the fitted distance. The aim point centres the subject's
    projected extent, which is not the box centre whenever the subject sits
    off-centre inside its own bounding box.
    """
    if not 1.0 <= margin <= 3.0:
        raise ValueError("margin must be between 1 and 3")
    for fov in (horizontal_fov_radians, vertical_fov_radians):
        if not 0 < fov < pi:
            raise ValueError("Camera field of view is invalid")
    center = tuple((low[i] + high[i]) / 2 for i in range(3))
    radius = sqrt(sum(((high[i] - low[i]) / 2) ** 2 for i in range(3)))
    if radius <= 1e-9:
        raise ValueError("Combined bounding box has zero size")

    forward = _normalize(view_direction)
    # Blender's track-to convention keeps the camera upright about world Z;
    # a straight-down view falls back to Y so the basis stays defined.
    world_up = (0.0, 0.0, 1.0) if abs(forward[2]) < .999 else (0.0, 1.0, 0.0)
    right = _normalize(_cross(forward, world_up))
    up = _normalize(_cross(right, forward))

    # Each point sets its own requirement. The camera sits a distance d behind
    # the centre along the view axis, so a point projecting ``depth`` along
    # that axis is (d + depth) in front of the lens: points deeper into the
    # scene are farther away and may therefore sit further off-axis. Taking the
    # strictest point is exact, where reserving the subject's whole depth for
    # every point -- as if the widest were also the nearest -- pushed the
    # camera roughly twice as far back as the subject needed.
    horizontal_tangent = tan(horizontal_fov_radians / 2)
    vertical_tangent = tan(vertical_fov_radians / 2)
    fitted = bounding_box_corners(low, high) if points is None else points
    projected = [
        (
            sum((point[i] - center[i]) * forward[i] for i in range(3)),
            sum((point[i] - center[i]) * right[i] for i in range(3)),
            sum((point[i] - center[i]) * up[i] for i in range(3)),
        )
        for point in fitted
    ]
    if not projected:
        raise ValueError("No points to frame")

    def fit(lateral_mid: float, vertical_mid: float) -> float:
        return max(
            max(
                margin * abs(lateral - lateral_mid) / horizontal_tangent - depth,
                margin * abs(vertical - vertical_mid) / vertical_tangent - depth,
            )
            for depth, lateral, vertical in projected
        )

    # Aim at the middle of what is actually on screen. Under perspective the
    # near side of a subject projects wider than the far side, so the aim that
    # centres the *image* is not the middle of the offsets; a few balancing
    # passes converge on it. Shifting the aim across the view plane leaves
    # every depth unchanged, so the fit still holds after each pass.
    lateral_mid = (
        min(p[1] for p in projected) + max(p[1] for p in projected)
    ) / 2
    vertical_mid = (
        min(p[2] for p in projected) + max(p[2] for p in projected)
    ) / 2
    def rebalance(offsets, middle, distance):
        """How far to move the aim so the extreme offsets sit either side."""
        screen = [
            ((offset - middle) / max(1e-6, distance + depth), depth)
            for depth, offset in offsets
        ]
        lowest = min(screen)
        highest = max(screen)
        bias = (lowest[0] + highest[0]) / 2
        # Moving the aim by d shifts a point's projection by d/(distance+depth),
        # so scaling by the *nearest* extreme keeps the step from overshooting
        # it. Scaling by the full distance overshoots roughly twofold and the
        # aim then oscillates instead of settling.
        return bias, bias * (distance + min(lowest[1], highest[1]))

    for _ in range(12):
        distance = fit(lateral_mid, vertical_mid)
        horizontal_bias, horizontal_step = rebalance(
            [(depth, lateral) for depth, lateral, _ in projected],
            lateral_mid, distance,
        )
        vertical_bias, vertical_step = rebalance(
            [(depth, vertical) for depth, _, vertical in projected],
            vertical_mid, distance,
        )
        if abs(horizontal_bias) < 1e-9 and abs(vertical_bias) < 1e-9:
            break
        lateral_mid += horizontal_step
        vertical_mid += vertical_step

    target = tuple(
        center[i] + right[i] * lateral_mid + up[i] * vertical_mid
        for i in range(3)
    )
    return target, radius, fit(lateral_mid, vertical_mid)  # type: ignore[return-value]


def fit_distance(low: Vector3, high: Vector3, minimum_fov_radians: float,
                 margin: float) -> tuple[Vector3, float, float]:
    if not 1.0 <= margin <= 3.0:
        raise ValueError("margin must be between 1 and 3")
    if not 0 < minimum_fov_radians < 3.141592653589793:
        raise ValueError("Camera field of view is invalid")
    center = tuple((low[i] + high[i]) / 2 for i in range(3))
    radius = sqrt(sum(((high[i] - low[i]) / 2) ** 2 for i in range(3)))
    if radius <= 1e-9:
        raise ValueError("Combined bounding box has zero size")
    distance = margin * radius / sin(minimum_fov_radians / 2)
    return center, radius, distance  # type: ignore[return-value]
