"""Refinement efficiency metrics.

Refinement buys visual quality with object count. This module measures what
that spend actually bought so plans that add many objects without silhouette
or detail value can be flagged before any Blender mutation.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import RefinementSpecification

# A refined object is expected to earn its objects. These thresholds warn
# rather than reject: an unusual object may legitimately sit outside them.
MIN_FEATURES_PER_COMPONENT = 1.2
MAX_OBJECTS_PER_COMPONENT = 4.5
MAX_REDUNDANT_FRACTION = .35


@dataclass(frozen=True, slots=True)
class RefinementEfficiencyReport:
    semantic_components: int
    total_objects: int
    primary_forms: int
    secondary_forms: int
    tertiary_details: int
    membranes: int
    transitions: int
    features_per_component: float
    objects_per_component: float
    estimated_vertices_per_component: float
    redundant_feature_ids: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def acceptable(self) -> bool:
        return not self.warnings


def _redundant_features(
    specification: RefinementSpecification,
) -> tuple[str, ...]:
    """Secondary forms that add no visible mass over their primary.

    A shell at or below a small fraction of its primary's cross-section is
    hidden inside it and costs an object for nothing.
    """
    redundant = []
    for component in specification.components:
        primary_width = max(
            (section.width for section in component.primary.sections),
            default=0.0,
        )
        for form in component.secondary:
            width = max(
                (section.width for section in form.sections), default=0.0
            )
            if primary_width > 0 and width <= primary_width * .18:
                redundant.append(form.feature_id)
    return tuple(redundant)


def evaluate_refinement_efficiency(
    specification: RefinementSpecification, *,
    estimated_vertices: int = 0,
) -> RefinementEfficiencyReport:
    components = max(1, specification.primary_count)
    objects = (
        specification.primary_count + specification.secondary_count
        + specification.tertiary_count + len(specification.membranes)
        + len(specification.transitions)
    )
    detail_features = (
        specification.secondary_count + specification.tertiary_count
        + len(specification.membranes)
    )
    redundant = _redundant_features(specification)

    features_per_component = round(detail_features / components, 3)
    objects_per_component = round(objects / components, 3)
    vertices_per_component = round(estimated_vertices / components, 1)

    warnings = []
    if features_per_component < MIN_FEATURES_PER_COMPONENT:
        warnings.append(
            "refinement adds few detail features per semantic component"
        )
    if objects_per_component > MAX_OBJECTS_PER_COMPONENT:
        warnings.append(
            "refinement adds many objects per semantic component"
        )
    if detail_features and len(redundant) / max(1, detail_features) > MAX_REDUNDANT_FRACTION:
        warnings.append("many secondary forms are hidden inside their primary")

    return RefinementEfficiencyReport(
        semantic_components=components,
        total_objects=objects,
        primary_forms=specification.primary_count,
        secondary_forms=specification.secondary_count,
        tertiary_details=specification.tertiary_count,
        membranes=len(specification.membranes),
        transitions=len(specification.transitions),
        features_per_component=features_per_component,
        objects_per_component=objects_per_component,
        estimated_vertices_per_component=vertices_per_component,
        redundant_feature_ids=redundant,
        warnings=tuple(warnings),
    )
