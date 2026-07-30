"""Turn placed semantic components into layered refined geometry.

One deterministic code path refines every object. The policy supplies the
shape vocabulary, the budget decides which levels are affordable, and seeded
asymmetry breaks up mechanical perfection within bounded limits.
"""

from __future__ import annotations

from random import Random

from generation_engine.models import ComponentNode

from .budget import budget_policy, estimate_topology, resolve_budget
from .models import (
    DetailBudget, DetailFeature, FormLevel, LoftSection, RefinedComponent,
    RefinementSpecification, SectionProfile, ShapeFeature, TransitionFeature,
    TransitionKind,
)
from .policies import RefinementPolicy, RoleShape, select_policy
from .validation import validate_refinement

Vector3 = tuple[float, float, float]

# Dimension conventions used by the two component producers.
WORLD_EXTENT = "world_extent"
ATTACHMENT_LENGTH = "attachment_length"

# Roles that should keep a compact, un-elongated form.
_COMPACT_ROLES = {"vision", "joint", "socket", "ground_contact"}


def _resample(curve: tuple[float, ...], count: int) -> list[float]:
    """Resample a relative curve to exactly ``count`` stations."""
    if count <= 1:
        return [curve[-1]]
    if len(curve) == 1:
        return [curve[0]] * count
    result = []
    for index in range(count):
        position = index / (count - 1) * (len(curve) - 1)
        low = int(position)
        high = min(low + 1, len(curve) - 1)
        blend = position - low
        result.append(curve[low] * (1 - blend) + curve[high] * blend)
    return result


_CURVED_PROFILES = {
    SectionProfile.CIRCULAR, SectionProfile.ELLIPTICAL,
    SectionProfile.TEARDROP, SectionProfile.LENS,
}


def _smooth_for(profile: SectionProfile, corner_radius: float) -> bool:
    """Smooth shading only where the cross-section is genuinely curved."""
    if profile in _CURVED_PROFILES:
        return True
    if profile is SectionProfile.ROUNDED_RECTANGULAR:
        return corner_radius > .35
    return False


def _dominant_axis(node: ComponentNode) -> int:
    return max(range(3), key=lambda index: node.dimensions[index])


def _form_axis(
    node: ComponentNode, convention: str = WORLD_EXTENT,
) -> tuple[Vector3, float, Vector3]:
    """Sweep axis, length, and start point for a component.

    Two producers use different dimension conventions and refinement must
    respect both:

    * ``world_extent`` (general composition) -- dimensions are true world-axis
      extents, so the sweep runs along the longest one. A wing attaches
      underneath but extends sideways; following the anchor would stand it on
      edge.
    * ``attachment_length`` (anatomy) -- dimensions are
      ``(cross, cross, length)`` measured along the attachment direction, so
      the sweep must follow the anchor or a limb collapses into a slab.
    """
    axis_index = _dominant_axis(node)
    length = max(1e-3, float(node.dimensions[axis_index]))
    direction = [0.0, 0.0, 0.0]
    direction[axis_index] = 1.0
    if node.attachment_point is not None:
        anchor = node.attachment_point
        delta = tuple(node.location[i] - anchor[i] for i in range(3))
        magnitude = sum(value * value for value in delta) ** .5
        if magnitude > 1e-4:
            unit = [value / magnitude for value in delta]
            if convention == ATTACHMENT_LENGTH:
                span = max(float(node.dimensions[2]), magnitude * 2.0)
                return (tuple(unit), span, tuple(anchor))
            if abs(unit[axis_index]) >= .5:
                return (tuple(unit), max(length, magnitude * 2.0), tuple(anchor))
    start = tuple(
        node.location[i] - direction[i] * length / 2 for i in range(3)
    )
    return (tuple(direction), length, start)


def _cross_dimensions(
    node: ComponentNode, axis_index: int,
    profile: SectionProfile | None = None,
    convention: str = WORLD_EXTENT,
) -> tuple[float, float]:
    # The attachment convention only holds for parts that actually have an
    # anchor; a root mass still measures as true world extents.
    anchored = convention == ATTACHMENT_LENGTH and node.attachment_point is not None
    others = (
        [0, 1] if anchored else [i for i in range(3) if i != axis_index]
    )
    first = float(node.dimensions[others[0]])
    second = float(node.dimensions[others[1]])
    if profile in (SectionProfile.LENS, SectionProfile.TEARDROP):
        # These profiles are directional: their sharp/wide axis is the width.
        # A blade must be wide across and thin through, not the reverse.
        return (max(first, second), min(first, second))
    return (first, second)


def _build_primary(
    node: ComponentNode, shape: RoleShape, sections: int, sides: int,
    jitter: float, convention: str = WORLD_EXTENT,
) -> ShapeFeature:
    axis, length, origin = _form_axis(node, convention)
    axis_index = _dominant_axis(node)
    width, height = _cross_dimensions(node, axis_index, shape.profile, convention)
    if node.semantic_role in _COMPACT_ROLES:
        sections = min(sections, 4)
    widths = _resample(shape.width_curve, sections)
    heights = _resample(shape.height_curve, sections)
    loft_sections = []
    for index in range(sections):
        wobble = 1.0 + jitter * ((index % 2) * 2 - 1) if jitter else 1.0
        loft_sections.append(LoftSection(
            width=max(.002, width * widths[index] * wobble),
            height=max(.002, height * heights[index]),
            profile=shape.profile,
            roll_degrees=shape.roll_degrees,
            corner_radius=shape.corner_radius,
        ))
    return ShapeFeature(
        feature_id=f"{node.component_id}_primary",
        component_id=node.component_id,
        level=FormLevel.PRIMARY,
        semantic_role=node.semantic_role,
        material_role=node.material_role,
        sections=tuple(loft_sections),
        axis=axis, length=length, origin=origin, sides=sides,
        # Smooth shading belongs to genuinely curved sections. Applying it to
        # a faceted profile rounds masonry and hard-surface panels into lumps.
        smooth=_smooth_for(shape.profile, shape.corner_radius),
        tags=("primary",),
    )


def _build_secondary(
    node: ComponentNode, shape: RoleShape, limit: int, sections: int,
    sides: int, convention: str = WORLD_EXTENT,
) -> tuple[ShapeFeature, ...]:
    if limit <= 0 or not shape.secondary:
        return ()
    axis, length, origin = _form_axis(node, convention)
    axis_index = _dominant_axis(node)
    width, height = _cross_dimensions(node, axis_index, shape.profile, convention)
    features = []
    for suffix, scale, station, profile in shape.secondary[:limit]:
        count = max(2, min(sections, 5))
        # Secondary forms are shorter shells riding on the primary mass.
        span = length * .34
        centre = tuple(
            origin[i] + axis[i] * (length * station) for i in range(3)
        )
        start = tuple(centre[i] - axis[i] * span / 2 for i in range(3))
        profile_sections = tuple(
            LoftSection(
                width=max(.002, width * scale * factor),
                height=max(.002, height * scale * factor),
                profile=profile,
                corner_radius=shape.corner_radius,
            )
            for factor in _resample((0.86, 1.0, 1.0, 0.86), count)
        )
        features.append(ShapeFeature(
            feature_id=f"{node.component_id}_{suffix}",
            component_id=node.component_id,
            level=FormLevel.SECONDARY,
            semantic_role=f"{node.semantic_role}_{suffix}",
            material_role=node.material_role,
            sections=profile_sections,
            axis=axis, length=span, origin=start, sides=sides,
            smooth=_smooth_for(profile, shape.corner_radius),
            tags=("secondary", suffix),
        ))
    return tuple(features)


def _build_details(
    node: ComponentNode, shape: RoleShape, policy: RefinementPolicy,
    limit: int, random: Random, convention: str = WORLD_EXTENT,
) -> tuple[DetailFeature, ...]:
    # None inherits the policy default; an explicit empty tuple means this
    # role takes no tertiary detail (a blade must stay clean).
    kinds = policy.detail_kinds if shape.detail_kinds is None else shape.detail_kinds
    if limit <= 0 or not kinds:
        return ()
    axis, length, origin = _form_axis(node, convention)
    axis_index = _dominant_axis(node)
    width, height = _cross_dimensions(node, axis_index, None, convention)
    details = []
    for index in range(limit):
        kind = kinds[index % len(kinds)]
        station = (index + 1) / (limit + 1)
        centre = tuple(
            origin[i] + axis[i] * (length * station) for i in range(3)
        )
        if kind in ("seam", "band", "wrap", "stringcourse"):
            dimensions = (width * 1.04, height * 1.04, max(.006, length * .035))
        elif kind == "vent":
            dimensions = (width * .34, height * .5, max(.006, length * .06))
        elif kind in ("ridge", "crenel"):
            dimensions = (width * .3, height * .3, max(.01, length * .12))
        elif kind == "spike":
            dimensions = (width * .18, height * .18, max(.012, length * .2))
        else:  # stud
            dimensions = (width * .16, height * .16, max(.006, length * .05))
        offset = random.uniform(-.04, .04) * width if policy.asymmetry_fraction else 0.0
        details.append(DetailFeature(
            feature_id=f"{node.component_id}_{kind}_{index + 1}",
            component_id=node.component_id,
            kind=kind,
            semantic_role=f"{node.semantic_role}_{kind}",
            material_role=node.material_role,
            location=(centre[0] + offset, centre[1], centre[2]),
            dimensions=dimensions,
            profile=SectionProfile.ROUNDED_RECTANGULAR,
            repeat_index=index,
        ))
    return tuple(details)


def _build_membranes(
    nodes: tuple[ComponentNode, ...], convention: str, limit: int,
) -> tuple:
    """Span surfaces between neighbouring struts of the same appendage.

    Reusable for any fanned structure -- dragon and bat wings, sails, fins,
    mechanical membrane panels. Struts are grouped by parent so the pass never
    connects unrelated parts.
    """
    from .models import MembraneFeature

    if limit <= 0:
        return ()
    groups: dict[str, list[ComponentNode]] = {}
    for node in nodes:
        haystack = f"{node.semantic_role} {node.component_id}".lower()
        if "membrane" not in haystack and "web" not in haystack:
            continue
        if node.parent_id is None:
            continue
        groups.setdefault(node.parent_id, []).append(node)

    by_id = {node.component_id: node for node in nodes}
    membranes = []
    for parent_id, struts in groups.items():
        struts = sorted(struts, key=lambda item: item.component_id)
        # The strut the fan hangs from is part of the surface too: without it
        # the leading area between the arm and the first finger stays open.
        parent = by_id.get(parent_id)
        if parent is not None and parent.attachment_point is not None:
            struts = [parent, *struts]
        if len(struts) < 2:
            continue
        for index in range(len(struts) - 1):
            if len(membranes) >= limit:
                break
            first, second = struts[index], struts[index + 1]
            root = first.attachment_point or first.location
            axis_a, length_a, origin_a = _form_axis(first, convention)
            axis_b, length_b, origin_b = _form_axis(second, convention)
            tip_a = tuple(
                origin_a[i] + axis_a[i] * length_a for i in range(3)
            )
            tip_b = tuple(
                origin_b[i] + axis_b[i] * length_b for i in range(3)
            )
            # A flat triangle reads as a cut-out. Bowing the trailing edge
            # outward with two intermediate points gives the panel a mild
            # curve using the same bounded outline -- no surface editing.
            span = sum(
                (tip_b[i] - tip_a[i]) ** 2 for i in range(3)
            ) ** .5
            sag = min(span * .16, max(first.dimensions) * .35)
            normal_hint = tuple(
                (tip_a[i] + tip_b[i]) / 2 - root[i] for i in range(3)
            )
            magnitude = sum(value ** 2 for value in normal_hint) ** .5 or 1.0
            bow = tuple(value / magnitude * sag for value in normal_hint)
            mid_a = tuple(
                tip_a[i] * .62 + tip_b[i] * .38 + bow[i] * .55
                for i in range(3)
            )
            mid_b = tuple(
                tip_a[i] * .38 + tip_b[i] * .62 + bow[i] * .55
                for i in range(3)
            )
            outline = (tuple(root), tip_a, mid_a, mid_b, tip_b)
            if len(set(outline)) < 3:
                continue
            # Thickness scales with the panel, not a fixed constant.
            thickness = max(
                .015, min(.08, span * .022)
            )
            membranes.append(MembraneFeature(
                feature_id=f"membrane_{first.component_id}_{second.component_id}",
                component_ids=(first.component_id, second.component_id),
                outline=outline, thickness=thickness,
                material_role=first.material_role,
                semantic_role="wing_membrane_surface",
            ))
    return tuple(membranes)


def _build_transitions(
    nodes: tuple[ComponentNode, ...], policy: RefinementPolicy, limit: int,
) -> tuple[TransitionFeature, ...]:
    """Collars/joints at parent-child junctions so parts read as one object."""
    if limit <= 0:
        return ()
    by_id = {node.component_id: node for node in nodes}
    kind = TransitionKind(policy.transition_kind)
    transitions = []
    for node in nodes:
        if len(transitions) >= limit:
            break
        parent = by_id.get(node.parent_id) if node.parent_id else None
        if parent is None or node.attachment_point is None:
            continue
        # Skip junctions where the child is a thin surface detail.
        smallest = min(node.dimensions)
        if smallest < 1e-3:
            continue
        # A collar only reads where there is a visible step in cross-section.
        # Emitting one at every junction inflates object count without
        # improving how the object looks.
        child_cross = max(node.dimensions[0], node.dimensions[1])
        parent_cross = max(parent.dimensions[0], parent.dimensions[1])
        if parent_cross <= 1e-6 or child_cross / parent_cross > .72:
            continue
        collar = min(
            max(node.dimensions[0], node.dimensions[1]) * 1.28,
            max(parent.dimensions) * .9,
        )
        thickness = max(.008, min(node.dimensions) * .55)
        transitions.append(TransitionFeature(
            feature_id=f"transition_{node.component_id}",
            parent_component_id=parent.component_id,
            child_component_id=node.component_id,
            kind=kind,
            location=tuple(node.attachment_point),
            dimensions=(collar, collar, thickness),
            material_role=node.material_role,
            profile=SectionProfile.ELLIPTICAL,
        ))
    return tuple(transitions)


def refine_components(
    nodes: tuple[ComponentNode, ...], *, family, budget: str | DetailBudget,
    specification_id: str = "refinement", asymmetry_seed: int | None = 7,
    policy: RefinementPolicy | None = None,
    convention: str = WORLD_EXTENT,
) -> RefinementSpecification:
    """Refine placed components into primary/secondary/tertiary geometry."""
    resolved_policy = policy or select_policy(family)
    limits = budget_policy(budget)
    random = Random(asymmetry_seed if asymmetry_seed is not None else 0)

    # Detail density is semantic, not uniform: the largest forms carry the
    # silhouette and earn tertiary detail first. Spraying details over every
    # small part inflates object count without improving how the object reads.
    volumes = {
        node.component_id: max(1e-9, node.dimensions[0] * node.dimensions[1]
                               * node.dimensions[2])
        for node in nodes
    }
    ranked = sorted(nodes, key=lambda n: volumes[n.component_id], reverse=True)
    detail_allowance: dict[str, int] = {node.component_id: 0 for node in nodes}
    if limits.allows(FormLevel.TERTIARY):
        # Project the secondary count each role will actually emit rather than
        # assuming every component takes the maximum; the pessimistic estimate
        # starved dense objects of all tertiary detail.
        projected_secondary = sum(
            min(
                limits.max_secondary_per_component,
                len(resolved_policy.shape_for(
                    node.semantic_role, node.component_id
                ).secondary),
            )
            for node in nodes
        )
        remaining = max(0, limits.max_total_features - len(nodes)
                        - projected_secondary
                        - min(limits.max_transitions, len(nodes)))
        largest = volumes[ranked[0].component_id] if ranked else 1.0
        for node in ranked:
            if remaining <= 0:
                break
            # Skip parts far smaller than the dominant mass.
            if volumes[node.component_id] < largest * .04:
                continue
            share = min(limits.max_details_per_component, remaining)
            detail_allowance[node.component_id] = share
            remaining -= share

    components: list[RefinedComponent] = []
    emitted = 0
    for node in nodes:
        shape = resolved_policy.shape_for(node.semantic_role, node.component_id)
        jitter = (
            resolved_policy.asymmetry_fraction * random.uniform(-1, 1)
            if asymmetry_seed is not None else 0.0
        )
        primary = _build_primary(
            node, shape, limits.sections_per_form, limits.sides, jitter,
            convention,
        )
        emitted += 1
        secondary: tuple[ShapeFeature, ...] = ()
        details: tuple[DetailFeature, ...] = ()
        if limits.allows(FormLevel.SECONDARY) and emitted < limits.max_total_features:
            secondary = _build_secondary(
                node, shape, limits.max_secondary_per_component,
                limits.sections_per_form, limits.sides, convention,
            )
            emitted += len(secondary)
        allowance = detail_allowance.get(node.component_id, 0)
        if allowance and emitted < limits.max_total_features:
            details = _build_details(
                node, shape, resolved_policy, allowance, random, convention,
            )
            emitted += len(details)
        components.append(RefinedComponent(
            component_id=node.component_id,
            semantic_role=node.semantic_role,
            policy=resolved_policy.name,
            primary=primary, secondary=secondary, details=details,
        ))

    transitions = ()
    membranes = ()
    if limits.allows(FormLevel.SECONDARY):
        membranes = _build_membranes(
            nodes, convention,
            min(12, max(0, limits.max_total_features - emitted)),
        )
        emitted += len(membranes)
        transitions = _build_transitions(
            nodes, resolved_policy,
            min(limits.max_transitions, max(0, limits.max_total_features - emitted)),
        )

    specification = RefinementSpecification(
        specification_id=specification_id,
        policy=resolved_policy.name,
        budget=resolve_budget(budget),
        components=tuple(components),
        transitions=transitions,
        membranes=membranes,
        asymmetry_seed=asymmetry_seed,
        notes=(
            "Procedural refinement; not sculpted or production topology.",
            f"policy={resolved_policy.name}",
        ),
    )
    result = validate_refinement(specification)
    if not result.valid:
        raise ValueError("; ".join(result.errors))
    return specification


def estimate_refinement_topology(
    specification: RefinementSpecification, *, sides: int = 16,
) -> tuple[int, int]:
    sections = max(
        (len(component.primary.sections) for component in specification.components),
        default=2,
    )
    return estimate_topology(
        specification.primary_count, specification.secondary_count,
        specification.tertiary_count, len(specification.transitions),
        sections=sections, sides=sides,
    )
