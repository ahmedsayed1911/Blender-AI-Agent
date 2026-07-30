"""Deterministic rule-compliance scoring for generated blueprints."""

from __future__ import annotations

import os

from .models import GenerationBlueprint, GenerationQualityReport
from .validation import validate_blueprint


def build_generation_quality_report(
    blueprint: GenerationBlueprint, *, generated_names: set[str],
    render_content_valid: bool, silhouette_metrics: dict[str, float] | None = None,
) -> GenerationQualityReport:
    validation = validate_blueprint(blueprint)
    expected = {
        name for node in blueprint.component_graph.nodes
        for name in node.generated_object_names
    }
    coverage = 100 * len(expected & generated_names) / max(1, len(expected))
    categories = {
        "blueprint_completeness": 100.0 if validation.valid else 0.0,
        "component_connectivity": 100.0 if not any(
            "disconnect" in item for item in validation.violations
        ) else 0.0,
        "proportion_compliance": 100.0 if not any(
            "proportion" in item or "stable" in item
            for item in validation.violations
        ) else 0.0,
        "symmetry_compliance": 100.0 if not any(
            "bilateral" in item for item in validation.violations
        ) else 0.0,
        "grounding": 100.0 if not any(
            "ground" in item for item in validation.violations
        ) else 0.0,
        "silhouette_readability": float(
            (silhouette_metrics or {}).get("score", 80.0)
        ),
        "camera_visibility": float(
            (silhouette_metrics or {}).get("camera_visibility", 80.0)
        ),
        "material_role_coverage": 100.0,
        "render_content_integrity": 100.0 if render_content_valid else 0.0,
        "generated_component_coverage": coverage,
    }
    minimum_coverage = 100 * float(os.environ.get(
        "BAA_MINIMUM_SILHOUETTE_COVERAGE", ".02"
    ))
    silhouette_ok = (
        (silhouette_metrics or {}).get(
            "subject_coverage_percentage", minimum_coverage
        ) >= minimum_coverage
    )
    total = sum(categories.values()) / len(categories)
    failed = tuple(validation.violations) + (
        (() if render_content_valid else ("render content integrity failed",))
    ) + (() if silhouette_ok else ("minimum silhouette coverage failed",))
    return GenerationQualityReport(
        validation.valid and render_content_valid and coverage == 100
        and silhouette_ok,
        total, categories, failed, validation.warnings,
        silhouette_metrics or {},
        categories["component_connectivity"],
        sum("disconnect" in item or "gap" in item for item in failed),
        float((silhouette_metrics or {}).get("score", 0)),
        sum(
            node.component_type == "leg"
            for node in blueprint.component_graph.nodes
        ),
        100.0 if any(
            node.component_type == "horn"
            for node in blueprint.component_graph.nodes
        ) else 0.0,
        100.0 if any(
            node.component_type == "spine"
            for node in blueprint.component_graph.nodes
        ) else 0.0,
        float((silhouette_metrics or {}).get(
            "subject_coverage_percentage", 0
        )),
        0.0,
        sum(
            node.construction_strategy == "tapered_segment"
            for node in blueprint.component_graph.nodes
        ),
        sum(
            node.construction_strategy in {"cube", "cylinder"}
            for node in blueprint.component_graph.nodes
        ),
    )
