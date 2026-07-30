"""Validated room dimensions and usable floor bounds."""

from __future__ import annotations

import os

from .models import DesignIntent, RoomSpecification

DEFAULTS = {
    "living_room": (6.0, 5.0, 2.7),
    "bedroom": (5.0, 4.5, 2.7),
    "office": (5.5, 4.5, 2.7),
    "coffee_shop": (9.0, 7.0, 3.2),
}


def resolve_room_specification(
    intent: DesignIntent, dimensions: tuple[float, float, float] | None = None,
) -> RoomSpecification:
    width, depth, height = dimensions or DEFAULTS[intent.room_type]
    minimum = float(os.environ.get("BAA_ROOM_MIN_DIMENSION", "2.5"))
    maximum = float(os.environ.get("BAA_ROOM_MAX_DIMENSION", "20"))
    if any(isinstance(v, bool) or not isinstance(v, (int, float))
           for v in (width, depth, height)):
        raise ValueError("Room dimensions must be numeric")
    if not minimum <= width <= maximum or not minimum <= depth <= maximum:
        raise ValueError(
            f"Room width/depth must be within {minimum}..{maximum} meters"
        )
    if not 2.2 <= height <= 6:
        raise ValueError("Room height must be within 2.2..6 meters")
    thickness = float(os.environ.get("BAA_WALL_THICKNESS", "0.1"))
    entrance = float(os.environ.get("BAA_ENTRANCE_CLEARANCE", "0.9"))
    if min(width, depth) < entrance + 1.5:
        raise ValueError("Room is too small to preserve entrance clearance")
    return RoomSpecification(
        float(width), float(depth), float(height), thickness, entrance,
        (-width / 2 + thickness, width / 2 - thickness,
         -depth / 2 + thickness, depth / 2 - thickness),
        intent.room_type,
    )
