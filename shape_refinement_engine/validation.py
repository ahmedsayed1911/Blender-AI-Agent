"""Deterministic refinement validation and complexity enforcement."""

from __future__ import annotations

from math import isfinite

from .budget import (
    MAX_DETAILS_PER_COMPONENT, MAX_ESTIMATED_FACES, MAX_ESTIMATED_VERTICES,
    MAX_GEOMETRY_OPERATIONS, MAX_SECONDARY_PER_COMPONENT,
    MAX_SECTIONS_PER_FORM, MAX_SIDES, MAX_TOTAL_FEATURES, MAX_TRANSITIONS,
    budget_policy,
)
from .models import (
    FormLevel, RefinementSpecification, RefinementValidationResult,
)


def validate_refinement(
    specification: RefinementSpecification,
) -> RefinementValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    limits = budget_policy(specification.budget)

    if not specification.components:
        errors.append("refinement requires at least one component")
    if specification.total_features > MAX_TOTAL_FEATURES:
        errors.append(f"refinement exceeds {MAX_TOTAL_FEATURES} total features")
    if len(specification.transitions) > MAX_TRANSITIONS:
        errors.append(f"transitions exceed {MAX_TRANSITIONS}")

    seen: set[str] = set()
    for component in specification.components:
        if component.component_id in seen:
            errors.append(f"duplicate refined component {component.component_id}")
        seen.add(component.component_id)

        if len(component.secondary) > MAX_SECONDARY_PER_COMPONENT:
            errors.append(
                f"{component.component_id} exceeds secondary form limit"
            )
        if len(component.details) > MAX_DETAILS_PER_COMPONENT:
            errors.append(f"{component.component_id} exceeds detail limit")

        # Budget gating: a level that the budget disallows must be absent.
        if component.secondary and not limits.allows(FormLevel.SECONDARY):
            errors.append(
                f"{component.component_id} has secondary forms outside its budget"
            )
        if component.details and not limits.allows(FormLevel.TERTIARY):
            errors.append(
                f"{component.component_id} has details outside its budget"
            )

        for form in (component.primary, *component.secondary):
            if not 2 <= len(form.sections) <= MAX_SECTIONS_PER_FORM:
                errors.append(f"{form.feature_id} has an unsafe section count")
            if not 6 <= form.sides <= MAX_SIDES:
                errors.append(f"{form.feature_id} has an unsafe side count")
            if not isfinite(form.length) or form.length <= 0:
                errors.append(f"{form.feature_id} has a non-positive length")
            magnitude = sum(value * value for value in form.axis) ** .5
            if not isfinite(magnitude) or magnitude <= 1e-6:
                errors.append(f"{form.feature_id} has a degenerate axis")
            for section in form.sections:
                if section.width <= 0 or section.height <= 0:
                    errors.append(f"{form.feature_id} has a zero-size section")

    known = {component.component_id for component in specification.components}
    for transition in specification.transitions:
        if transition.parent_component_id not in known \
                or transition.child_component_id not in known:
            errors.append(
                f"{transition.feature_id} references an unknown component"
            )
        if any(value <= 0 for value in transition.dimensions):
            errors.append(f"{transition.feature_id} has non-positive dimensions")

    if specification.budget and not specification.components:
        warnings.append("budget selected but nothing to refine")

    return RefinementValidationResult(
        not errors, tuple(dict.fromkeys(errors)), tuple(warnings)
    )


def validate_refinement_complexity(
    operation_count: int, estimated_vertices: int, estimated_faces: int,
) -> RefinementValidationResult:
    """Enforce absolute ceilings before any Blender mutation."""
    errors = []
    if operation_count > MAX_GEOMETRY_OPERATIONS:
        errors.append(
            f"refined geometry operations exceed {MAX_GEOMETRY_OPERATIONS}"
        )
    if estimated_vertices > MAX_ESTIMATED_VERTICES:
        errors.append("estimated vertices exceed the refinement limit")
    if estimated_faces > MAX_ESTIMATED_FACES:
        errors.append("estimated faces exceed the refinement limit")
    return RefinementValidationResult(not errors, tuple(errors))
