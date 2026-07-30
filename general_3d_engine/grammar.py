"""Bounded composition grammar.

Objects are built by combining a small set of reusable structural patterns.
A pattern knows how to emit semantic components for a role; it knows nothing
about swords, robots, or spaceships. New object kinds are expressed as
combinations of these patterns rather than as new generators.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .limits import (
    MAX_CHAIN_SEGMENTS, MAX_RADIAL_COUNT, MAX_REPEAT, MAX_STACK_SECTIONS,
)
from .models import (
    AttachmentKind, GeometryHint, SemanticComponent, SymmetryKind,
)

Vector3 = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class PatternRequest:
    """One invocation of a composition pattern."""

    pattern: str
    role: str
    parent_id: str
    material_role: str
    size: Vector3
    offset: Vector3 = (0.0, 0.0, 0.0)
    orientation: Vector3 = (0.0, 0.0, 0.0)
    geometry_hint: GeometryHint = GeometryHint.BOX
    count: int = 1
    spread: float = 0.0
    grounded: bool = False
    attachment: AttachmentKind = AttachmentKind.CENTER
    tags: tuple[str, ...] = ()
    taper: float = 1.0


def _component(request, component_id, *, parent, offset, size,
               symmetry_group=None, mirror_sign=0, repeat_index=0,
               orientation=None, grounded=None, hint=None, tags=()):
    return SemanticComponent(
        component_id=component_id,
        semantic_role=request.role,
        parent_id=parent,
        geometry_hint=hint or request.geometry_hint,
        attachment=request.attachment,
        material_role=request.material_role,
        relative_size=size,
        relative_offset=offset,
        orientation=orientation or request.orientation,
        symmetry_group=symmetry_group,
        mirror_sign=mirror_sign,
        repeat_index=repeat_index,
        grounded=request.grounded if grounded is None else grounded,
        tags=tuple(request.tags) + tuple(tags),
    )


def single(request: PatternRequest) -> tuple[SemanticComponent, ...]:
    """One standalone part: hull, torso, blade, pommel, roof, lid."""
    return (_component(
        request, request.role, parent=request.parent_id,
        offset=request.offset, size=request.size,
    ),)


def axial_body(request: PatternRequest) -> tuple[SemanticComponent, ...]:
    """A dominant central mass other parts attach to."""
    return (_component(
        request, request.role, parent=request.parent_id,
        offset=request.offset, size=request.size, tags=("axial_body",),
    ),)


def bilateral_appendages(request: PatternRequest) -> tuple[SemanticComponent, ...]:
    """Mirrored left/right parts: wings, arms, legs, fins, side panels."""
    span = max(1, request.count // 2)
    group = f"{request.role}_pair"
    components = []
    for index in range(span):
        for side, sign in (("left", 1), ("right", -1)):
            lateral = request.offset[1] + sign * request.spread
            longitudinal = request.offset[0] - index * request.size[0] * 1.15
            components.append(_component(
                request, f"{request.role}_{side}_{index + 1}",
                parent=request.parent_id,
                offset=(longitudinal, lateral, request.offset[2]),
                size=request.size,
                symmetry_group=f"{group}_{index + 1}",
                mirror_sign=sign, repeat_index=index,
                orientation=(
                    request.orientation[0] * sign,
                    request.orientation[1],
                    request.orientation[2] * sign,
                ),
            ))
    return tuple(components)


def radial_appendages(request: PatternRequest) -> tuple[SemanticComponent, ...]:
    """Parts distributed around an axis: engine rings, tower corners, fins."""
    from math import cos, radians, sin

    count = max(1, min(request.count, MAX_RADIAL_COUNT))
    group = f"{request.role}_radial"
    components = []
    for index in range(count):
        angle = 360.0 * index / count
        components.append(_component(
            request, f"{request.role}_{index + 1}",
            parent=request.parent_id,
            offset=(
                request.offset[0] + request.spread * cos(radians(angle)),
                request.offset[1] + request.spread * sin(radians(angle)),
                request.offset[2],
            ),
            size=request.size,
            symmetry_group=group, repeat_index=index,
            orientation=(0.0, 0.0, angle),
        ))
    return tuple(components)


def stacked_sections(request: PatternRequest) -> tuple[SemanticComponent, ...]:
    """Vertically stacked tiers: tower storeys, chest layers, engine stages."""
    count = max(1, min(request.count, MAX_STACK_SECTIONS))
    components = []
    height = request.size[2]
    for index in range(count):
        shrink = request.taper ** index
        components.append(_component(
            request, f"{request.role}_{index + 1}",
            parent=request.parent_id if index == 0
            else f"{request.role}_{index}",
            offset=(
                request.offset[0], request.offset[1],
                request.offset[2] + height * (index + .5),
            ),
            size=(
                request.size[0] * shrink, request.size[1] * shrink, height,
            ),
            repeat_index=index,
            grounded=request.grounded and index == 0,
        ))
    return tuple(components)


def segmented_chain(request: PatternRequest) -> tuple[SemanticComponent, ...]:
    """A tapering run of linked segments: tails, necks, barrels, masts."""
    count = max(1, min(request.count, MAX_CHAIN_SEGMENTS))
    components = []
    for index in range(count):
        shrink = request.taper ** index
        components.append(_component(
            request, f"{request.role}_{index + 1}",
            parent=request.parent_id if index == 0
            else f"{request.role}_{index}",
            offset=(
                request.offset[0] + request.size[0] * (index + .5),
                request.offset[1], request.offset[2],
            ),
            size=(
                request.size[0], request.size[1] * shrink,
                request.size[2] * shrink,
            ),
            repeat_index=index,
        ))
    return tuple(components)


def repeated_band(request: PatternRequest) -> tuple[SemanticComponent, ...]:
    """Evenly spaced repeats along one axis: bands, ribs, battlements."""
    count = max(1, min(request.count, MAX_REPEAT))
    components = []
    for index in range(count):
        fraction = (index + .5) / count - .5
        components.append(_component(
            request, f"{request.role}_{index + 1}",
            parent=request.parent_id,
            offset=(
                request.offset[0] + fraction * request.spread,
                request.offset[1], request.offset[2],
            ),
            size=request.size, repeat_index=index,
        ))
    return tuple(components)


PATTERNS: dict[str, Callable[[PatternRequest], tuple[SemanticComponent, ...]]] = {
    "single": single,
    "axial_body": axial_body,
    "bilateral_appendages": bilateral_appendages,
    "radial_appendages": radial_appendages,
    "stacked_sections": stacked_sections,
    "segmented_chain": segmented_chain,
    "repeated_band": repeated_band,
}

# Structural concepts expressed through the patterns above. These are naming
# conventions for readable specs, never separate code paths.
CONCEPT_PATTERNS = {
    "base": "single", "shell": "single", "panel": "single",
    "support": "single", "enclosure": "single", "handle": "single",
    "blade": "single", "head": "single", "opening": "single",
    "roof_section": "single", "joint": "single", "wheel": "single",
    "tube": "segmented_chain", "limb": "segmented_chain",
    "wing": "bilateral_appendages", "wall_section": "radial_appendages",
    "tower": "stacked_sections",
}

SYMMETRY_BY_PATTERN = {
    "bilateral_appendages": SymmetryKind.BILATERAL,
    "radial_appendages": SymmetryKind.RADIAL,
}


def expand_pattern(request: PatternRequest) -> tuple[SemanticComponent, ...]:
    """Expand one bounded pattern request into semantic components."""
    handler = PATTERNS.get(request.pattern)
    if handler is None:
        raise ValueError(f"Unsupported composition pattern: {request.pattern}")
    if request.count < 1:
        raise ValueError("pattern count must be at least 1")
    return handler(request)


def framed_opening(request: PatternRequest) -> tuple[SemanticComponent, ...]:
    """An opening that reads as depth: surround, recessed panel, lintel.

    A dark box laid on a wall reads as a sticker. Pushing a panel inward
    behind a protruding frame gives the eye two depth cues without any
    boolean operation. Reusable for doors, gates, arches, windows, and
    arrow slits.
    """
    width, height, depth = request.size
    # The surround stands proud of the wall face.
    surround = _component(
        request, f"{request.role}_surround", parent=request.parent_id,
        offset=request.offset,
        size=(depth * .55, width * 1.34, height * 1.2),
        tags=("opening_frame",),
    )
    # The panel sits behind it, inside the wall.
    recess = _component(
        request, f"{request.role}_recess", parent=f"{request.role}_surround",
        offset=(
            request.offset[0] - depth * .52,
            request.offset[1],
            request.offset[2],
        ),
        size=(depth * .5, width, height),
        hint=GeometryHint.BOX, tags=("opening_recess",),
    )
    # A lintel or arch head caps the opening.
    lintel = _component(
        request, f"{request.role}_lintel", parent=f"{request.role}_surround",
        offset=(
            request.offset[0],
            request.offset[1],
            request.offset[2] + height * .62,
        ),
        size=(depth * .62, width * 1.4, height * .2),
        tags=("opening_head",),
    )
    return (surround, recess, lintel)


def battlement_ring(request: PatternRequest) -> tuple[SemanticComponent, ...]:
    """Alternating merlons around a perimeter as one bounded repetition.

    Emits merlons only -- the gaps between them are the crenels -- so a
    parapet costs a handful of objects rather than hundreds.
    """
    from math import cos, radians, sin

    count = max(2, min(request.count, MAX_RADIAL_COUNT))
    components = []
    for index in range(count):
        angle = 360.0 * index / count
        components.append(_component(
            request, f"{request.role}_{index + 1}", parent=request.parent_id,
            offset=(
                request.offset[0] + request.spread * cos(radians(angle)),
                request.offset[1] + request.spread * sin(radians(angle)),
                request.offset[2],
            ),
            size=request.size, repeat_index=index,
            orientation=(0.0, 0.0, angle),
            symmetry_group=f"{request.role}_parapet",
            tags=("battlement",),
        ))
    return tuple(components)


def stepped_base(request: PatternRequest) -> tuple[SemanticComponent, ...]:
    """A plinth of progressively narrower courses.

    Gives a building a deliberate footing instead of a single slab that
    reads as a puddle once shaded.
    """
    count = max(1, min(request.count, MAX_STACK_SECTIONS))
    components = []
    height = request.size[2]
    for index in range(count):
        shrink = request.taper ** index
        components.append(_component(
            request, f"{request.role}_{index + 1}",
            parent=request.parent_id if index == 0
            else f"{request.role}_{index}",
            offset=(
                request.offset[0], request.offset[1],
                request.offset[2] + height * (index + .5),
            ),
            size=(
                request.size[0] * shrink, request.size[1] * shrink, height,
            ),
            repeat_index=index,
            grounded=request.grounded and index == 0,
            tags=("plinth",),
        ))
    return tuple(components)


PATTERNS["framed_opening"] = framed_opening
PATTERNS["battlement_ring"] = battlement_ring
PATTERNS["stepped_base"] = stepped_base

CONCEPT_PATTERNS["opening"] = "framed_opening"
CONCEPT_PATTERNS["battlement"] = "battlement_ring"
CONCEPT_PATTERNS["base"] = "stepped_base"
