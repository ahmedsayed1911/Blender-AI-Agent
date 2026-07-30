"""Resolve semantic objects into placed components.

Converts relative proportions into absolute dimensions/locations, derives
attachment points, then emits the existing ``ComponentNode`` type so the whole
downstream pipeline (geometry_engine, GLB export, animation, ownership) is
reused unchanged.
"""

from __future__ import annotations

from generation_engine.models import ComponentNode

from .materials import resolve_material_role
from .models import (
    AttachmentKind, GeometryHint, ObjectSpecification, SemanticComponent,
)

Vector3 = tuple[float, float, float]

# Allowlisted hint -> existing controlled construction strategy.
_STRATEGY = {
    GeometryHint.BOX: "cube",
    GeometryHint.CYLINDER: "cylinder",
    GeometryHint.SPHERE: "sphere",
    GeometryHint.TAPERED: "tapered_segment",
    GeometryHint.BLADE: "tapered_segment",
    GeometryHint.SHELL: "sphere",
    GeometryHint.DISC: "cylinder",
    GeometryHint.TUBE: "tapered_segment",
    GeometryHint.CONE: "tapered_segment",
}

# Hint -> component_type understood by geometry_engine's profile/tool routing.
_COMPONENT_TYPE = {
    GeometryHint.BOX: "panel",
    GeometryHint.CYLINDER: "support",
    GeometryHint.SPHERE: "mass",
    GeometryHint.TAPERED: "limb",
    GeometryHint.BLADE: "blade",
    GeometryHint.SHELL: "shell",
    GeometryHint.DISC: "disc",
    GeometryHint.TUBE: "tube",
    GeometryHint.CONE: "cone",
}

_ATTACHMENT_DELTA = {
    AttachmentKind.FRONT: (-.5, 0.0, 0.0),
    AttachmentKind.BACK: (.5, 0.0, 0.0),
    AttachmentKind.LEFT: (0.0, -.5, 0.0),
    AttachmentKind.RIGHT: (0.0, .5, 0.0),
    AttachmentKind.TOP: (0.0, 0.0, -.5),
    AttachmentKind.BOTTOM: (0.0, 0.0, .5),
    AttachmentKind.RADIAL: (0.0, 0.0, -.5),
    AttachmentKind.CENTER: (0.0, 0.0, -.5),
}


def _attachment_point(
    component: SemanticComponent, location: Vector3, dimensions: Vector3,
    parent_location: Vector3 | None,
) -> Vector3 | None:
    """Anchor on the component's own face indicated by its attachment side.

    The anchor stays on the child's own axis rather than being pulled toward
    the parent centre: downstream geometry sweeps each part from its anchor
    through its centre, so a parent-biased anchor would tilt every radially
    placed upright into a diagonal strut.
    """
    if component.parent_id is None:
        return None
    delta = _ATTACHMENT_DELTA[component.attachment]
    return tuple(
        location[axis] + delta[axis] * dimensions[axis] for axis in range(3)
    )


def axis_gaps(
    location: Vector3, dimensions: Vector3,
    parent_location: Vector3, parent_dimensions: Vector3,
) -> tuple[float, float, float]:
    """Per-axis separation between two axis-aligned boxes (0 when overlapping)."""
    gaps = []
    for axis in range(3):
        separation = abs(location[axis] - parent_location[axis])
        touching = (dimensions[axis] + parent_dimensions[axis]) / 2
        gaps.append(max(0.0, separation - touching))
    return (gaps[0], gaps[1], gaps[2])


def _touches(
    first: tuple[Vector3, Vector3], second: tuple[Vector3, Vector3],
    tolerance: float,
) -> bool:
    gaps = axis_gaps(first[0], first[1], second[0], second[1])
    return sum(value ** 2 for value in gaps) ** .5 <= tolerance


def detached_components(
    specification: ObjectSpecification,
    placements: dict[str, tuple[Vector3, Vector3]], *, tolerance: float = .02,
) -> tuple[str, ...]:
    """Components that touch no other component at all.

    Distance from the declared parent is deliberately not the test: a robot
    foot parents to the pelvis but is physically bridged by the thigh and
    shin, so a parent-proximity rule would call correct structures broken.
    A part is disconnected only when nothing in the object touches it.
    """
    detached = []
    for component in specification.components:
        if component.parent_id is None:
            continue
        placement = placements.get(component.component_id)
        if placement is None:
            continue
        connected = any(
            _touches(placement, other_placement, tolerance)
            for other_id, other_placement in placements.items()
            if other_id != component.component_id
        )
        if not connected:
            detached.append(component.component_id)
    return tuple(detached)


def _descendants(specification: ObjectSpecification) -> dict[str, list[str]]:
    children: dict[str, list[str]] = {}
    for component in specification.components:
        if component.parent_id is not None:
            children.setdefault(component.parent_id, []).append(
                component.component_id
            )
    return children


def snap_detached_children(
    specification: ObjectSpecification,
    placements: dict[str, tuple[Vector3, Vector3]], *, tolerance: float = .02,
) -> dict[str, tuple[Vector3, Vector3]]:
    """Deterministically reattach parts that touch nothing.

    A planner can propose a part floating free of the whole object (a windmill
    nacelle hovering above its tower). Rather than reject the structure, each
    such part is translated until its box touches its parent, carrying its
    descendants with it. Parts already touching something are left alone, and
    grounded parts are never moved because the floor anchors them.
    """
    by_id = {c.component_id: c for c in specification.components}
    children = _descendants(specification)
    result = dict(placements)

    order: list[str] = []
    stack = [specification.root_id]
    while stack:
        current = stack.pop()
        order.append(current)
        stack.extend(children.get(current, ()))

    for component_id in order:
        component = by_id.get(component_id)
        if component is None or component.parent_id is None or component.grounded:
            continue
        if component_id not in detached_components(
            specification, result, tolerance=tolerance
        ):
            continue
        parent_placement = result.get(component.parent_id)
        child_placement = result.get(component_id)
        if parent_placement is None or child_placement is None:
            continue
        location, dimensions = child_placement
        parent_location, parent_dimensions = parent_placement
        gaps = axis_gaps(
            location, dimensions, parent_location, parent_dimensions
        )
        # Close every separated axis: a diagonally offset child needs more
        # than its dominant axis corrected before the boxes actually touch.
        shift = [
            (-1.0 if location[axis] > parent_location[axis] else 1.0)
            * gaps[axis]
            for axis in range(3)
        ]

        subtree = [component_id]
        pending = [component_id]
        while pending:
            current = pending.pop()
            for child_id in children.get(current, ()):
                subtree.append(child_id)
                pending.append(child_id)
        for member in subtree:
            member_location, member_dimensions = result[member]
            result[member] = (
                (
                    member_location[0] + shift[0],
                    member_location[1] + shift[1],
                    member_location[2] + shift[2],
                ),
                member_dimensions,
            )
    return result


def place_components(
    specification: ObjectSpecification, *, stage_offset_x: float = 0.0,
    unit_scale: float = 1.0,
) -> tuple[dict[str, tuple[Vector3, Vector3]], dict[str, Vector3]]:
    """Resolve every component into absolute (location, dimensions).

    Component proportions are authored in object-space units; ``unit_scale``
    applies a uniform resize. ``overall_dimensions`` on the specification is a
    nominal declaration -- the true extent is measured by :func:`measure_bounds`
    after placement.
    """
    unit = float(unit_scale)
    if unit <= 0:
        raise ValueError("unit_scale must be strictly positive")
    placements: dict[str, tuple[Vector3, Vector3]] = {}
    anchors: dict[str, Vector3] = {}
    by_id = {c.component_id: c for c in specification.components}

    for component in specification.components:
        dimensions = tuple(
            max(1e-3, float(value) * unit) for value in component.relative_size
        )
        location = (
            float(component.relative_offset[0]) * unit + stage_offset_x,
            float(component.relative_offset[1]) * unit,
            float(component.relative_offset[2]) * unit,
        )
        placements[component.component_id] = (location, dimensions)

    placements = snap_detached_children(specification, placements)

    # General grounding rule, applied to every object family alike: an object
    # declaring ground contact is seated exactly on z=0; one that does not is
    # only lifted far enough to stop penetrating the floor.
    lowest = min(loc[2] - dim[2] / 2 for loc, dim in placements.values())
    grounded = any(c.grounded for c in specification.components)
    shift = -lowest if grounded else max(0.0, -lowest)
    if shift:
        placements = {
            component_id: (
                (location[0], location[1], location[2] + shift), dimensions
            )
            for component_id, (location, dimensions) in placements.items()
        }

    for component in specification.components:
        location, dimensions = placements[component.component_id]
        parent = by_id.get(component.parent_id) if component.parent_id else None
        parent_location = (
            placements[parent.component_id][0] if parent is not None else None
        )
        anchor = _attachment_point(
            component, location, dimensions, parent_location
        )
        if anchor is not None:
            anchors[component.component_id] = anchor
    return placements, anchors


def compile_to_component_nodes(
    specification: ObjectSpecification, *, stage_offset_x: float = 0.0,
    unit_scale: float = 1.0,
) -> tuple[ComponentNode, ...]:
    """Emit existing ComponentNode values for the downstream pipeline."""
    placements, anchors = place_components(
        specification, stage_offset_x=stage_offset_x, unit_scale=unit_scale,
    )
    nodes = []
    for component in specification.components:
        location, dimensions = placements[component.component_id]
        rules = tuple(component.tags)
        if component.grounded:
            rules += ("grounded",)
        nodes.append(ComponentNode(
            component.component_id,
            _COMPONENT_TYPE[component.geometry_hint],
            component.parent_id,
            component.semantic_role,
            dimensions,
            location,
            tuple(float(value) for value in component.orientation),
            anchors.get(component.component_id),
            component.symmetry_group,
            resolve_material_role(component.material_role),
            _STRATEGY[component.geometry_hint],
            () if component.parent_id is None else (component.parent_id,),
            tuple(dict.fromkeys(rules)),
        ))
    return tuple(nodes)


def measure_bounds(
    placements: dict[str, tuple[Vector3, Vector3]],
) -> tuple[float, float, float]:
    """Overall width/depth/height actually occupied by placed components."""
    if not placements:
        return (1.0, 1.0, 1.0)
    extents = []
    for axis in range(3):
        lows = [loc[axis] - dim[axis] / 2 for loc, dim in placements.values()]
        highs = [loc[axis] + dim[axis] / 2 for loc, dim in placements.values()]
        extents.append(max(1e-6, max(highs) - min(lows)))
    return (extents[0], extents[1], extents[2])


def ground_offset(
    placements: dict[str, tuple[Vector3, Vector3]],
) -> float:
    """How far the object must rise so nothing sits below z=0."""
    if not placements:
        return 0.0
    lowest = min(loc[2] - dim[2] / 2 for loc, dim in placements.values())
    return -lowest if lowest < 0 else 0.0
