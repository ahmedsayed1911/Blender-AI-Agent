"""Typed results returned by controlled Blender geometry Tools."""

from dataclasses import dataclass

from core.design_models import TransformData


@dataclass(frozen=True, slots=True)
class RenderIsolationResult:
    """Outcome of restricting rendering to one owned revision."""

    revision_id: str
    visible_owned_count: int
    hidden_owned_count: int
    always_visible_count: int
    hidden_unowned_count: int
    untouched_unowned_count: int


@dataclass(frozen=True, slots=True)
class GeometryObjectResult:
    name: str
    object_type: str
    transform: TransformData
    plan_id: str
    job_id: str
    revision_id: str
    component_id: str
    semantic_role: str
    profile: str
    vertex_count: int
    edge_count: int
    face_count: int
    loose_elements: int
    non_manifold_count: int
    degenerate_face_count: int
