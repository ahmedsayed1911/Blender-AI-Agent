"""Semantic post-execution quality reporting."""

from __future__ import annotations

from .models import ComponentPlan, DesignQualityReport, LayoutValidationResult


def build_quality_report(
    plan: ComponentPlan, layout: LayoutValidationResult, *,
    existing_names: set[str], render_content_valid: bool,
) -> DesignQualityReport:
    def present(component):
        if component.generated_objects:
            return set(component.generated_objects) <= existing_names
        if component.component_type == "floor":
            prefix = "Room_Floor_"
        elif component.component_type == "wall":
            prefix = "Room_BackWall_"
        elif component.component_type in {"floor_lamp", "ceiling_light"}:
            return f"{component.name}_Light" in existing_names
        else:
            prefix = f"{component.name}_"
        return any(name.startswith(prefix) for name in existing_names)

    matched = sum(present(component) for component in plan.components)
    semantic = matched / max(1, len(plan.components)) * 100
    style = 100.0 if all(
        component.material_role in plan.style.palette.roles
        for component in plan.components if component.material_role
    ) else 0.0
    scores = (semantic, layout.total_score, 100.0, style,
              100.0 if render_content_valid else 0.0)
    return DesignQualityReport(
        layout.valid and semantic == 100 and render_content_valid
        and layout.total_score >= layout.minimum_passing_score,
        semantic, layout.total_score, 100.0, style, render_content_valid,
        layout.warnings, sum(scores) / len(scores),
        layout.scores, layout.failed_rules, layout.occupancy_percentages,
        layout.screen_space_percentages, layout.occlusion_ratios,
        layout.selected_camera_candidate, layout.repairs,
        layout.minimum_passing_score,
    )
