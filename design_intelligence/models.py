"""Canonical typed models for deterministic design intelligence."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from typing import Any

from core.design_models import ColorRGBA, Vector3

ROOM_TYPES = ("living_room", "bedroom", "office", "coffee_shop")
STYLES = ("modern", "scandinavian", "industrial", "minimalist")
COMPONENT_TYPES = (
    "floor", "wall", "sofa", "coffee_table", "side_table", "bed",
    "nightstand", "desk", "chair", "bookshelf", "rug", "floor_lamp",
    "ceiling_light", "counter", "cafe_table", "camera_rig",
)
CONSTRAINT_TYPES = (
    "inside_room", "against_wall", "centered_on_wall", "in_front_of",
    "beside", "aligned_with", "minimum_clearance", "non_overlap", "facing",
    "centered_between", "reachable_from", "preserve_walkway",
)


def _finite_positive(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not isfinite(float(value)) or value <= 0:
        raise ValueError(f"{name} must be a finite positive number")
    return float(value)


@dataclass(frozen=True, slots=True)
class DesignIntent:
    raw_request: str
    room_type: str
    style: str
    purpose: str
    requested_components: tuple[str, ...]
    preferred_colors: tuple[str, ...] = ()
    requested_features: tuple[str, ...] = ()
    exclusions: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    lighting_intent: str = "balanced_warm"

    def __post_init__(self) -> None:
        if self.room_type not in ROOM_TYPES:
            raise ValueError(f"Unsupported room type: {self.room_type}")
        if self.style not in STYLES:
            raise ValueError(f"Unsupported style: {self.style}")
        unknown = set(self.requested_components) - set(COMPONENT_TYPES)
        if unknown:
            raise ValueError(f"Unsupported components: {sorted(unknown)}")


@dataclass(frozen=True, slots=True)
class ColorPalette:
    roles: dict[str, ColorRGBA]

    def __post_init__(self) -> None:
        for role, rgba in self.roles.items():
            if len(rgba) != 4 or any(
                isinstance(v, bool) or not isfinite(float(v)) or not 0 <= v <= 1
                for v in rgba
            ):
                raise ValueError(f"Invalid RGBA color for palette role {role}")


@dataclass(frozen=True, slots=True)
class StyleProfile:
    style_name: str
    palette: ColorPalette
    material_guidance: tuple[str, ...]
    shape_language: tuple[str, ...]
    lighting_guidance: tuple[str, ...]
    camera_guidance: tuple[str, ...]
    default_spacing: float
    recommended_components: dict[str, tuple[str, ...]]


@dataclass(frozen=True, slots=True)
class RoomSpecification:
    width: float
    depth: float
    height: float
    wall_thickness: float
    entrance_clearance: float
    usable_bounds: tuple[float, float, float, float]
    room_type: str

    def __post_init__(self) -> None:
        for name in ("width", "depth", "height", "wall_thickness",
                     "entrance_clearance"):
            _finite_positive(getattr(self, name), name)
        if self.room_type not in ROOM_TYPES:
            raise ValueError(f"Unsupported room type: {self.room_type}")


@dataclass(frozen=True, slots=True)
class SpatialConstraint:
    constraint_type: str
    subject: str
    target: str | None = None
    minimum: float | None = None

    def __post_init__(self) -> None:
        if self.constraint_type not in CONSTRAINT_TYPES:
            raise ValueError(f"Unsupported constraint: {self.constraint_type}")


@dataclass(frozen=True, slots=True)
class LayoutZone:
    name: str
    bounds: tuple[float, float, float, float]
    purpose: str


@dataclass(frozen=True, slots=True)
class ComponentDefinition:
    component_type: str
    construction_strategy: str
    default_dimensions: Vector3
    minimum_dimensions: Vector3
    maximum_dimensions: Vector3
    anchor_policy: str
    required_subcomponents: tuple[str, ...]
    supported_styles: tuple[str, ...]
    semantic_tags: tuple[str, ...]
    material_roles: tuple[str, ...]
    collection: str
    suggested_bevel: float


@dataclass(frozen=True, slots=True)
class ComponentInstance:
    instance_id: str
    component_type: str
    name: str
    dimensions: Vector3
    location: Vector3
    rotation_degrees: Vector3
    bounding_box: tuple[float, float, float, float]
    material_role: str
    collection: str
    relationships: tuple[SpatialConstraint, ...] = ()
    generated_objects: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ComponentPlan:
    plan_id: str
    intent: DesignIntent
    room: RoomSpecification
    style: StyleProfile
    components: tuple[ComponentInstance, ...]
    constraints: tuple[SpatialConstraint, ...]
    camera_side: str
    composition_targets: tuple[str, ...]
    camera_view_direction: Vector3 = (0.3, 1.0, -0.35)
    camera_candidate: str = "front_left"
    repairs: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class LayoutValidationResult:
    valid: bool
    violations: tuple[str, ...]
    warnings: tuple[str, ...]
    component_bounds: dict[str, tuple[float, float, float, float]]
    clearance_measurements: dict[str, float]
    assumptions: tuple[str, ...]
    scores: dict[str, float]
    total_score: float
    occupancy_percentages: dict[str, float] = field(default_factory=dict)
    furniture_zone_occupancy: float = 0.0
    free_space_percentage: float = 100.0
    screen_space_percentages: dict[str, float] = field(default_factory=dict)
    occlusion_ratios: dict[str, float] = field(default_factory=dict)
    selected_camera_candidate: str = ""
    camera_candidate_scores: dict[str, float] = field(default_factory=dict)
    failed_rules: tuple[str, ...] = ()
    repairs: tuple[str, ...] = ()
    minimum_passing_score: float = 75.0


@dataclass(frozen=True, slots=True)
class DesignQualityReport:
    valid: bool
    semantic_completeness: float
    layout_compliance: float
    transform_compliance: float
    style_role_compliance: float
    render_content_valid: bool
    warnings: tuple[str, ...]
    total_score: float
    category_scores: dict[str, float] = field(default_factory=dict)
    failed_rules: tuple[str, ...] = ()
    occupancy_percentages: dict[str, float] = field(default_factory=dict)
    screen_space_percentages: dict[str, float] = field(default_factory=dict)
    occlusion_ratios: dict[str, float] = field(default_factory=dict)
    selected_camera_candidate: str = ""
    repairs: tuple[str, ...] = ()
    minimum_passing_score: float = 75.0
