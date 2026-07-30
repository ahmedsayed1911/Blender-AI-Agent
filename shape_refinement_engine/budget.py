"""Detail budgets and hard refinement limits.

A prompt cannot buy more geometry: budgets only choose which form levels are
enabled and how many features each level may emit, and every budget is
clamped by the absolute ceilings below.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import DetailBudget, FormLevel

# Absolute ceilings. No budget, prompt, or policy may exceed these.
MAX_TOTAL_FEATURES = 220
MAX_SECONDARY_PER_COMPONENT = 6
MAX_DETAILS_PER_COMPONENT = 10
MAX_TRANSITIONS = 48
MAX_SECTIONS_PER_FORM = 16
MAX_SIDES = 32
MAX_ESTIMATED_VERTICES = 240_000
MAX_ESTIMATED_FACES = 240_000
MAX_GEOMETRY_OPERATIONS = 260


@dataclass(frozen=True, slots=True)
class BudgetPolicy:
    levels: tuple[FormLevel, ...]
    max_total_features: int
    max_secondary_per_component: int
    max_details_per_component: int
    max_transitions: int
    sections_per_form: int
    sides: int

    def allows(self, level: FormLevel) -> bool:
        return level in self.levels


_BUDGETS: dict[DetailBudget, BudgetPolicy] = {
    DetailBudget.DRAFT: BudgetPolicy(
        levels=(FormLevel.PRIMARY,),
        max_total_features=60, max_secondary_per_component=0,
        max_details_per_component=0, max_transitions=0,
        sections_per_form=4, sides=10,
    ),
    DetailBudget.STANDARD: BudgetPolicy(
        levels=(FormLevel.PRIMARY, FormLevel.SECONDARY),
        max_total_features=110, max_secondary_per_component=2,
        max_details_per_component=0, max_transitions=18,
        sections_per_form=6, sides=14,
    ),
    DetailBudget.HIGH: BudgetPolicy(
        levels=(FormLevel.PRIMARY, FormLevel.SECONDARY, FormLevel.TERTIARY),
        max_total_features=170, max_secondary_per_component=3,
        max_details_per_component=3, max_transitions=32,
        sections_per_form=8, sides=18,
    ),
    DetailBudget.PRESENTATION: BudgetPolicy(
        levels=(FormLevel.PRIMARY, FormLevel.SECONDARY, FormLevel.TERTIARY),
        max_total_features=MAX_TOTAL_FEATURES,
        max_secondary_per_component=4, max_details_per_component=5,
        max_transitions=MAX_TRANSITIONS,
        sections_per_form=10, sides=22,
    ),
}


def resolve_budget(value: str | DetailBudget) -> DetailBudget:
    """Map a quality/refinement string onto a detail budget."""
    if isinstance(value, DetailBudget):
        return value
    normalized = str(value or "").strip().lower()
    return {
        "draft": DetailBudget.DRAFT,
        "fast": DetailBudget.DRAFT,
        "blockout": DetailBudget.DRAFT,
        "standard": DetailBudget.STANDARD,
        "balanced": DetailBudget.STANDARD,
        "refined": DetailBudget.STANDARD,
        "high": DetailBudget.HIGH,
        "quality": DetailBudget.HIGH,
        "presentation": DetailBudget.PRESENTATION,
    }.get(normalized, DetailBudget.STANDARD)


def budget_policy(budget: str | DetailBudget) -> BudgetPolicy:
    policy = _BUDGETS[resolve_budget(budget)]
    # Clamp defensively so a future edit cannot raise a budget above the caps.
    return BudgetPolicy(
        levels=policy.levels,
        max_total_features=min(policy.max_total_features, MAX_TOTAL_FEATURES),
        max_secondary_per_component=min(
            policy.max_secondary_per_component, MAX_SECONDARY_PER_COMPONENT
        ),
        max_details_per_component=min(
            policy.max_details_per_component, MAX_DETAILS_PER_COMPONENT
        ),
        max_transitions=min(policy.max_transitions, MAX_TRANSITIONS),
        sections_per_form=min(policy.sections_per_form, MAX_SECTIONS_PER_FORM),
        sides=min(policy.sides, MAX_SIDES),
    )


def estimate_topology(
    primary: int, secondary: int, details: int, transitions: int,
    *, sections: int, sides: int,
) -> tuple[int, int]:
    """Deterministic vertex/face estimate for a refinement plan."""
    form_vertices = sections * sides
    detail_vertices = 2 * max(6, sides // 2)
    vertices = (
        (primary + secondary) * form_vertices
        + (details + transitions) * detail_vertices
    )
    faces = int(vertices * 0.95)
    return vertices, faces
