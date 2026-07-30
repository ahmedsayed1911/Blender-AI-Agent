"""Deterministic camera-space silhouette/readability measurements."""

from __future__ import annotations

from design_intelligence.composition import select_camera_candidate
from design_intelligence.models import ComponentInstance

from .models import GenerationBlueprint, GenerationDomain


def measure_silhouette(blueprint: GenerationBlueprint) -> dict[str, float]:
    components = tuple(
        ComponentInstance(
            node.component_id, node.component_type,
            node.generated_object_names[0], node.dimensions, node.location,
            node.rotation_degrees,
            (
                node.location[0]-node.dimensions[0]/2,
                node.location[0]+node.dimensions[0]/2,
                node.location[1]-node.dimensions[1]/2,
                node.location[1]+node.dimensions[1]/2,
            ),
            node.material_role, "GeneratedSubject",
        )
        for node in blueprint.component_graph.nodes
    )
    primary = (
        {"base", "arm", "joint", "shade", "housing"}
        if blueprint.domain == GenerationDomain.HARD_SURFACE_PRODUCT else
        {"body", "neck", "head", "leg", "tail", "horn"}
    )
    selected, _ = select_camera_candidate(components, primary)
    coverage = sum(selected.screen_percentages.values())
    visible = sum(value >= .25 for value in selected.screen_percentages.values())
    mean_occlusion = sum(selected.occlusion_ratios.values()) / max(
        1, len(selected.occlusion_ratios)
    )
    return {
        "score": selected.score,
        "camera_visibility": min(100.0, coverage*3.0),
        "subject_coverage_percentage": coverage,
        "visible_component_percentage": (
            100.0*visible/max(1, len(components))
        ),
        "mean_occlusion_ratio": mean_occlusion,
        "empty_frame_ratio": max(0.0, 1.0-coverage/100.0),
    }
