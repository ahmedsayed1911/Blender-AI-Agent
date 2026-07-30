"""Canonical, Blender-independent geometry planning models."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


Vector3 = tuple[float, float, float]


class RefinementLevel(str, Enum):
    BLOCKOUT = "blockout"
    REFINED = "refined"
    PRESENTATION = "presentation"


class ProfileType(str, Enum):
    CIRCULAR = "circular"
    ELLIPTICAL = "elliptical"
    ROUNDED_RECTANGULAR = "rounded_rectangular"
    TAPERED_RECTANGULAR = "tapered_rectangular"
    TRUNCATED_CONICAL = "truncated_conical"


@dataclass(frozen=True, slots=True)
class GeometryIntent:
    domain: str
    subject: str
    refinement_level: RefinementLevel


@dataclass(frozen=True, slots=True)
class SkeletonNode:
    node_id: str
    semantic_role: str
    position: Vector3
    radius: float
    orientation: Vector3 = (0.0, 0.0, 0.0)
    parent_id: str | None = None
    symmetry_group: str | None = None
    attachment_tags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SkeletonEdge:
    edge_id: str
    start_node_id: str
    end_node_id: str
    semantic_role: str
    start_radius: float
    end_radius: float
    curve_profile: str = "linear"
    segment_count: int = 1
    surface_strategy: str = "profiled_segment"


@dataclass(frozen=True, slots=True)
class SkeletonGraph:
    nodes: tuple[SkeletonNode, ...]
    edges: tuple[SkeletonEdge, ...]
    root_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CrossSectionProfile:
    profile_id: str
    profile_type: ProfileType
    dimensions: tuple[float, float]
    corner_radius: float = 0.0


@dataclass(frozen=True, slots=True)
class SurfaceSegment:
    segment_id: str
    component_id: str
    semantic_role: str
    skeleton_edge_id: str | None
    profile_id: str
    material_role: str
    continuity_overlap: float = 0.03


@dataclass(frozen=True, slots=True)
class AttachmentDefinition:
    attachment_id: str
    parent_component_id: str
    child_component_id: str
    anchor: Vector3
    minimum_overlap: float


@dataclass(frozen=True, slots=True)
class AttachmentResult:
    attachment_id: str
    connected: bool
    measured_gap: float


@dataclass(frozen=True, slots=True)
class ContinuityConstraint:
    component_ids: tuple[str, ...]
    maximum_gap: float


@dataclass(frozen=True, slots=True)
class SymmetryDefinition:
    symmetry_id: str
    component_ids: tuple[str, ...]
    axis: str = "Y"
    tolerance: float = 0.05


@dataclass(frozen=True, slots=True)
class GeometryOperation:
    operation_id: str
    tool_name: str
    component_id: str
    semantic_role: str
    arguments: dict[str, Any]
    dependencies: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class GeometryPlan:
    plan_id: str
    refinement_level: RefinementLevel
    operations: tuple[GeometryOperation, ...]
    estimated_vertices: int
    estimated_faces: int


@dataclass(frozen=True, slots=True)
class TopologyReport:
    object_count: int
    vertex_count: int
    edge_count: int
    face_count: int
    loose_elements: int = 0
    non_manifold_count: int = 0
    degenerate_face_count: int = 0
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class GeometryValidationResult:
    valid: bool
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class GeometryQualityReport:
    score: float
    refinement_level: RefinementLevel
    component_connectivity: float
    surface_continuity: float
    grounded_component_count: int
    profile_usage: int
    procedural_segment_usage: int
    primitive_fallback_count: int
    topology: TopologyReport
    limitations: tuple[str, ...] = (
        "procedural geometry; not professional sculpting",
        "topology is not guaranteed game-ready",
    )


@dataclass(frozen=True, slots=True)
class GeometryRepairAction:
    repair_id: str
    component_id: str
    issue: str
    action: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class GeometrySpecification:
    specification_id: str
    intent: GeometryIntent
    skeleton: SkeletonGraph
    profiles: tuple[CrossSectionProfile, ...]
    surfaces: tuple[SurfaceSegment, ...]
    attachments: tuple[AttachmentDefinition, ...]
    continuity: tuple[ContinuityConstraint, ...]
    symmetry: tuple[SymmetryDefinition, ...]
    material_roles: tuple[str, ...]
    camera_subjects: tuple[str, ...]
    validation_rules: tuple[str, ...]
    limitations: tuple[str, ...]
