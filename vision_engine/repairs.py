"""Contracts for converting critique into a separately validated repair plan."""

from __future__ import annotations

from dataclasses import dataclass

from core.design_models import DesignPlan
from design_runtime.planning import validate_design_plan

from .models import EvidenceState, VisualCritique, VisualIssue


@dataclass(frozen=True, slots=True)
class RepairRequest:
    critique: VisualCritique
    owned_object_names: tuple[str, ...]
    camera_name: str
    maximum_steps: int = 8


def reconcile_evidence(
    critique: VisualCritique,
    *,
    confirmed_terms: tuple[str, ...] = (),
    conflicting_terms: tuple[str, ...] = (),
    deterministic_only: tuple[str, ...] = (),
) -> tuple[VisualIssue, ...]:
    """Attach explicit provenance without turning visual guesses into facts."""
    result = []
    for issue in critique.issues:
        text = issue.description.lower()
        state = EvidenceState.VISION_ONLY
        if any(term.lower() in text for term in conflicting_terms):
            state = EvidenceState.CONFLICTING_EVIDENCE
        elif any(term.lower() in text for term in confirmed_terms):
            state = EvidenceState.CONFIRMED_BY_BOTH
        result.append(VisualIssue(
            issue.description, issue.category, issue.confidence, state
        ))
    result.extend(VisualIssue(
        description, "deterministic", 1.0,
        EvidenceState.DETERMINISTIC_ONLY,
    ) for description in deterministic_only)
    return tuple(result)


def validate_repair_plan(
    plan: DesignPlan, request: RepairRequest, tools: list[dict],
) -> DesignPlan:
    if len(plan.steps) > request.maximum_steps:
        raise ValueError("Repair plan exceeds bounded step count")
    allowed = {
        "transform_object", "frame_camera_on_objects", "aim_camera_at",
        "create_light", "configure_render", "render_preview",
    }
    for step in plan.steps:
        if step.tool_name not in allowed:
            raise ValueError(f"Tool is not allowed in visual repair: {step.tool_name}")
        for key in ("object_name", "camera_name"):
            value = step.arguments.get(key)
            if key == "object_name" and value is not None \
                    and value not in request.owned_object_names:
                raise ValueError(f"Repair references unowned object: {value}")
            if key == "camera_name" and value is not None \
                    and value != request.camera_name:
                raise ValueError("Repair references an unexpected camera")
        names = step.arguments.get("object_names")
        if names and not set(names) <= set(request.owned_object_names):
            raise ValueError("Camera repair includes unowned objects")
    return validate_design_plan(
        plan, tools, max_steps=request.maximum_steps
    )


class BoundedVisionLoop:
    def __init__(self, maximum_iterations=2, improvement_threshold=3.0):
        if not 1 <= maximum_iterations <= 2:
            raise ValueError("vision loop iterations must be 1 or 2")
        if improvement_threshold < 0:
            raise ValueError("improvement threshold cannot be negative")
        self.maximum_iterations = maximum_iterations
        self.improvement_threshold = improvement_threshold

    def stop_reason(
        self, before_score: float, after_score: float, iteration: int,
        actionable_issues: int,
    ) -> str:
        delta = after_score - before_score
        if delta < 0:
            return "score_regressed"
        if delta >= self.improvement_threshold:
            return "improvement_threshold_met"
        if actionable_issues == 0:
            return "no_actionable_issues"
        if iteration >= self.maximum_iterations:
            return "maximum_iterations_reached"
        return "improvement_below_threshold"
