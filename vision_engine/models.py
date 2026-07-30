"""Canonical typed results for read-only visual evaluation."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True, slots=True)
class VisualCategory:
    score: float
    issues: tuple[str, ...] = ()

    def __post_init__(self):
        if not 0 <= self.score <= 100:
            raise ValueError("visual category score must be 0..100")

class EvidenceState(str, Enum):
    VISION_ONLY = "vision_only"
    DETERMINISTIC_ONLY = "deterministic_only"
    CONFIRMED_BY_BOTH = "confirmed_by_both"
    CONFLICTING_EVIDENCE = "conflicting_evidence"


@dataclass(frozen=True, slots=True)
class VisualIssue:
    description: str
    category: str
    confidence: float
    evidence_state: EvidenceState = EvidenceState.VISION_ONLY

    def __post_init__(self):
        if not 0 <= self.confidence <= 1:
            raise ValueError("issue confidence must be 0..1")


@dataclass(frozen=True, slots=True)
class VisualCritique:
    overall_score: float
    subject_visibility: VisualCategory
    camera_framing: VisualCategory
    composition: VisualCategory
    lighting: VisualCategory
    proportions: VisualCategory
    silhouette_readability: VisualCategory
    component_connectivity: VisualCategory
    floating_components: VisualCategory
    component_visibility: VisualCategory
    empty_frame_percentage: float
    subject_coverage_percentage: float
    issues: tuple[VisualIssue, ...]
    repair_recommendations: tuple[str, ...]
    confidence: float
    summary: str

    def __post_init__(self):
        for value in (
            self.overall_score, self.empty_frame_percentage,
            self.subject_coverage_percentage,
        ):
            if not 0 <= value <= 100:
                raise ValueError("visual percentages and scores must be 0..100")
        if not 0 <= self.confidence <= 1:
            raise ValueError("critique confidence must be 0..1")

    @property
    def camera(self) -> VisualCategory:
        return self.camera_framing

    @property
    def object_coverage_percentage(self) -> float:
        return self.subject_coverage_percentage

    @property
    def recommended_repairs(self) -> tuple[str, ...]:
        return self.repair_recommendations


@dataclass(frozen=True, slots=True)
class VisualComparison:
    before_score: float
    after_score: float
    improvement: float
    threshold: float
    improved: bool


@dataclass(frozen=True, slots=True)
class VisionBeforeAfter:
    before_score: float
    after_score: float
    score_delta: float
    improved_categories: tuple[str, ...]
    regressed_categories: tuple[str, ...]
    resolved_issues: tuple[str, ...]
    unresolved_issues: tuple[str, ...]
    new_issues: tuple[str, ...]
    visually_helped: bool
    confidence: float

    @property
    def repairs_visibly_helped(self) -> bool:
        return self.visually_helped


@dataclass(frozen=True, slots=True)
class VisionIteration:
    iteration: int
    critique: VisualCritique
    repair_plan_id: str | None = None
    repair_executed: bool = False
