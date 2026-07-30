"""Canonical pure-Python models for domain-independent generation."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import isfinite
from typing import Any, Protocol


Vector3 = tuple[float, float, float]


class GenerationDomain(str, Enum):
    INTERIOR_ENVIRONMENT = "interior_environment"
    HARD_SURFACE_PRODUCT = "hard_surface_product"
    STYLIZED_CREATURE = "stylized_creature"
    GENERAL_OBJECT = "general_object"


@dataclass(frozen=True, slots=True)
class GenerationIntent:
    raw_request: str
    domain: GenerationDomain
    category: str
    subtype: str
    style: str
    purpose: str
    target_scale: Vector3
    requested_features: tuple[str, ...] = ()
    materials: tuple[str, ...] = ()
    colors: tuple[str, ...] = ()
    symmetry: str = "none"
    pose: str = "neutral"
    detail_level: str = "medium"
    render_intent: str = "preview"
    exclusions: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.raw_request.strip() or not self.category.strip():
            raise ValueError("raw_request and category are required")
        if len(self.target_scale) != 3 or any(
            isinstance(value, bool) or not isfinite(float(value))
            or float(value) <= 0 for value in self.target_scale
        ):
            raise ValueError("target_scale requires three finite positive values")
        if self.symmetry not in {"none", "bilateral_x"}:
            raise ValueError(f"Unsupported symmetry policy: {self.symmetry}")
        if self.detail_level not in {"low", "medium"}:
            raise ValueError("detail_level must be low or medium")


@dataclass(frozen=True, slots=True)
class GenerationConstraint:
    rule: str
    component_ids: tuple[str, ...]
    tolerance: float = 0.05


@dataclass(frozen=True, slots=True)
class ComponentNode:
    component_id: str
    component_type: str
    parent_id: str | None
    semantic_role: str
    dimensions: Vector3
    location: Vector3
    rotation_degrees: Vector3 = (0.0, 0.0, 0.0)
    attachment_point: Vector3 | None = None
    symmetry_group: str | None = None
    material_role: str = "primary_body"
    construction_strategy: str = "cube"
    dependencies: tuple[str, ...] = ()
    validation_rules: tuple[str, ...] = ()
    generated_object_names: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for label, vector, positive in (
            ("dimensions", self.dimensions, True),
            ("location", self.location, False),
            ("rotation_degrees", self.rotation_degrees, False),
        ):
            if len(vector) != 3 or any(
                isinstance(value, bool) or not isfinite(float(value))
                or (positive and float(value) <= 0) for value in vector
            ):
                raise ValueError(f"{label} must contain three valid numbers")


@dataclass(frozen=True, slots=True)
class ComponentGraph:
    root_id: str
    nodes: tuple[ComponentNode, ...]


@dataclass(frozen=True, slots=True)
class GenerationBlueprint:
    blueprint_id: str
    domain: GenerationDomain
    category: str
    style: str
    dimensions: Vector3
    root_component: str
    component_graph: ComponentGraph
    constraints: tuple[GenerationConstraint, ...]
    material_roles: tuple[str, ...]
    symmetry_policy: str
    detail_level: str
    camera_subjects: tuple[str, ...]
    validation_rules: tuple[str, ...]
    assumptions: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class GenerationValidationResult:
    valid: bool
    violations: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class GenerationQualityReport:
    valid: bool
    total_score: float
    category_scores: dict[str, float]
    failed_rules: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    silhouette_metrics: dict[str, float] = field(default_factory=dict)
    component_continuity_score: float = 100.0
    visible_gap_count: int = 0
    silhouette_separation_score: float = 0.0
    visible_limb_count: int = 0
    horn_visibility: float = 0.0
    spine_visibility: float = 0.0
    subject_screen_coverage: float = 0.0
    preexisting_object_interference: float = 0.0
    procedural_geometry_usage: int = 0
    primitive_only_fallback_count: int = 0


class GeneratorPlugin(Protocol):
    domain: GenerationDomain
    name: str
    version: str
    supported_categories: tuple[str, ...]
    supported_styles: tuple[str, ...]
    supported_features: tuple[str, ...]
    limitations: tuple[str, ...]
    required_tools: tuple[str, ...]
    maximum_complexity: int

    def build_blueprint(self, intent: GenerationIntent) -> GenerationBlueprint: ...
    def validate_blueprint(
        self, blueprint: GenerationBlueprint
    ) -> GenerationValidationResult: ...
    def compile_plan(self, blueprint: GenerationBlueprint, **kwargs: Any): ...
