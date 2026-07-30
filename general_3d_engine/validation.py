"""Deterministic structural validation for general semantic objects.

Everything here is checked before any Blender mutation. Findings are
structural only; artistic quality is explicitly not assessed.
"""

from __future__ import annotations

from .limits import (
    MAX_COMPONENTS, MAX_DEPTH, MAX_RELATIVE_DIMENSION,
    MAX_SYMMETRY_EXPANSIONS, MIN_RELATIVE_DIMENSION,
)
from .models import (
    ObjectSpecification, StructuralQualityReport, StructureValidationResult,
    SymmetryKind,
)


def _depth_map(specification: ObjectSpecification) -> dict[str, int]:
    parents = {c.component_id: c.parent_id for c in specification.components}
    depths: dict[str, int] = {}
    for component_id in parents:
        depth, current, seen = 0, component_id, set()
        while parents.get(current) is not None:
            if current in seen:
                return {}
            seen.add(current)
            current = parents[current]
            depth += 1
            if depth > MAX_DEPTH * 4:
                return {}
        depths[component_id] = depth
    return depths


def validate_object_specification(
    specification: ObjectSpecification, *,
    max_components: int = MAX_COMPONENTS, max_depth: int = MAX_DEPTH,
) -> StructureValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    components = specification.components
    ids = [component.component_id for component in components]

    if not components or len(components) > max_components:
        errors.append(f"component count must be between 1 and {max_components}")
    if len(ids) != len(set(ids)):
        errors.append("component IDs must be unique")

    known = set(ids)
    roots = [c for c in components if c.parent_id is None]
    if len(roots) != 1:
        errors.append("object requires exactly one root component")
    for component in components:
        if component.parent_id is not None and component.parent_id not in known:
            errors.append(
                f"{component.component_id} has unknown parent "
                f"{component.parent_id}"
            )
        for value in component.relative_size:
            if not MIN_RELATIVE_DIMENSION <= value <= MAX_RELATIVE_DIMENSION:
                errors.append(
                    f"{component.component_id} has an out-of-range dimension"
                )
                break

    depths = _depth_map(specification)
    if not depths and components:
        errors.append("object hierarchy contains a cycle")
    elif depths and max(depths.values()) > max_depth:
        errors.append(f"hierarchy depth exceeds {max_depth}")

    for relation in specification.relations:
        if relation.parent_id not in known or relation.child_id not in known:
            errors.append(f"relation {relation.relation_id} references unknown component")

    if len(specification.symmetry_groups) > MAX_SYMMETRY_EXPANSIONS:
        errors.append(f"symmetry groups exceed {MAX_SYMMETRY_EXPANSIONS}")
    for group in specification.symmetry_groups:
        if any(member not in known for member in group.member_ids):
            errors.append(f"symmetry group {group.group_id} references unknown members")
        if group.kind is SymmetryKind.BILATERAL and len(group.member_ids) != 2:
            errors.append(
                f"bilateral group {group.group_id} requires exactly two members"
            )
        if len(group.member_ids) < 2:
            errors.append(f"symmetry group {group.group_id} requires 2+ members")

    if not any(component.grounded for component in components):
        warnings.append("object declares no grounded component")

    return StructureValidationResult(
        not errors, tuple(dict.fromkeys(errors)), tuple(warnings)
    )


def build_structural_quality_report(
    specification: ObjectSpecification, placements: dict | None = None, *,
    ground_tolerance: float = .02,
) -> StructuralQualityReport:
    """Summarize deterministic structural findings.

    ``placements`` maps component_id -> (location, dimensions) once layout has
    run; without it only graph-level findings are reported.
    """
    result = validate_object_specification(specification)
    depths = _depth_map(specification)
    known = {c.component_id for c in specification.components}

    disconnected = tuple(
        c.component_id for c in specification.components
        if c.parent_id is not None and c.parent_id not in known
    )
    penetrating: list[str] = []
    floating: list[str] = []
    zero_sized: list[str] = []
    detached: tuple[str, ...] = ()

    if placements:
        from .layout import detached_components

        detached = detached_components(specification, placements)
        for component in specification.components:
            placement = placements.get(component.component_id)
            if placement is None:
                continue
            location, dimensions = placement
            if any(value <= 0 for value in dimensions):
                zero_sized.append(component.component_id)
                continue
            bottom = location[2] - dimensions[2] / 2
            if bottom < -ground_tolerance:
                penetrating.append(component.component_id)
            if component.grounded and bottom > ground_tolerance:
                floating.append(component.component_id)

    warnings = list(result.warnings)
    if zero_sized:
        warnings.append("zero-sized components were detected")

    return StructuralQualityReport(
        structurally_valid=result.valid and not penetrating and not floating
        and not zero_sized and not detached,
        component_count=len(specification.components),
        max_depth=max(depths.values()) if depths else 0,
        grounded_component_count=sum(
            1 for c in specification.components if c.grounded
        ),
        symmetry_group_count=len(specification.symmetry_groups),
        disconnected_component_ids=tuple(
            dict.fromkeys((*disconnected, *detached))
        ),
        ground_penetration_ids=tuple(penetrating),
        floating_component_ids=tuple(floating),
        proportion_violation_ids=tuple(
            c.component_id for c in specification.components
            if any(
                not MIN_RELATIVE_DIMENSION <= value <= MAX_RELATIVE_DIMENSION
                for value in c.relative_size
            )
        ),
        warnings=tuple(dict.fromkeys(warnings)),
    )
