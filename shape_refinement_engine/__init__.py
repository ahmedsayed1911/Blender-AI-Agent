"""Controlled shape, surface, and detail refinement.

Sits between semantic composition and presentation geometry: a placed
component becomes a primary swept form plus bounded secondary forms,
tertiary details, and junction transitions. Pure Python, no bpy, no
executable geometry descriptions.
"""

from .articulation import (
    ArticulationReadiness, ArticulationSpecification, JointKind,
    SemanticJoint, build_articulation, evaluate_articulation,
)
from .budget import (
    MAX_GEOMETRY_OPERATIONS, MAX_TOTAL_FEATURES, BudgetPolicy, budget_policy,
    estimate_topology, resolve_budget,
)
from .compiler import compile_refinement_plan
from .models import (
    DetailBudget, DetailFeature, FormLevel, LoftSection, RefinedComponent,
    RefinementSpecification, RefinementValidationResult, SectionProfile,
    ShapeFeature, SilhouetteFinding, SilhouetteReport, TransitionFeature,
    TransitionKind,
)
from .policies import (
    ARCHITECTURAL, BLADED, MECHANICAL, ORGANIC, POLICIES, RefinementPolicy,
    RoleShape, policy_by_name, select_policy,
)
from .refiner import estimate_refinement_topology, refine_components
from .silhouette import analyze_silhouette, repair_silhouette
from .validation import validate_refinement, validate_refinement_complexity

__all__ = [
    "ArticulationReadiness", "ArticulationSpecification",
    "JointKind", "SemanticJoint", "build_articulation",
    "evaluate_articulation",
    "ARCHITECTURAL", "BLADED", "BudgetPolicy", "DetailBudget",
    "DetailFeature", "FormLevel", "LoftSection", "MAX_GEOMETRY_OPERATIONS",
    "MAX_TOTAL_FEATURES", "MECHANICAL", "ORGANIC", "POLICIES",
    "RefinedComponent", "RefinementPolicy", "RefinementSpecification",
    "RefinementValidationResult", "RoleShape", "SectionProfile",
    "ShapeFeature", "SilhouetteFinding", "SilhouetteReport",
    "TransitionFeature", "TransitionKind", "analyze_silhouette",
    "budget_policy", "compile_refinement_plan", "estimate_refinement_topology",
    "estimate_topology", "policy_by_name", "refine_components",
    "repair_silhouette", "resolve_budget", "select_policy",
    "validate_refinement", "validate_refinement_complexity",
]
