"""Canonical typed models for safe visual styling and preview rendering."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from core.design_models import Vector3


@dataclass(frozen=True, slots=True)
class ModifierResult:
    object_name: str
    modifier_name: str
    modifier_type: str
    width: float
    segments: int
    limit_method: str
    angle_degrees: float
    applied: bool = False


@dataclass(frozen=True, slots=True)
class ProceduralModifierResult:
    object_name: str
    modifier_name: str
    modifier_type: str
    levels: int
    render_levels: int
    applied: bool = False


@dataclass(frozen=True, slots=True)
class ShadingResult:
    object_name: str
    previous_smooth: bool
    smooth: bool
    polygon_count: int


@dataclass(frozen=True, slots=True)
class CollectionData:
    name: str
    parent_collection: Optional[str]
    object_names: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CollectionMoveResult:
    object_name: str
    previous_collections: tuple[str, ...]
    new_collections: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CameraAimResult:
    camera_name: str
    target_location: Vector3
    previous_rotation_degrees: Vector3
    rotation_degrees: Vector3
    roll_degrees: float


@dataclass(frozen=True, slots=True)
class CameraFramingData:
    camera_name: str
    object_names: tuple[str, ...]
    bounds_min: Vector3
    bounds_max: Vector3
    target_location: Vector3
    previous_location: Vector3
    previous_rotation_degrees: Vector3
    location: Vector3
    rotation_degrees: Vector3
    view_direction: Vector3
    distance: float
    margin: float
    lens: float
    clip_start: float
    clip_end: float
    visible_objects: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RenderContentStats:
    luminance_min: float
    luminance_max: float
    luminance_mean: float
    luminance_stddev: float
    background_rgb: tuple[float, float, float]
    changed_pixel_percentage: float
    content_valid: bool
    blank_space_percentage: float = 0.0
    lower_region_content_percentage: float = 0.0
    center_region_content_percentage: float = 0.0
    side_region_content_percentage: float = 0.0
    edge_density_top: float = 0.0
    edge_density_center: float = 0.0
    edge_density_bottom: float = 0.0


@dataclass(frozen=True, slots=True)
class RenderSettingsData:
    engine: str
    resolution_x: int
    resolution_y: int
    resolution_percentage: int
    samples: int
    transparent_background: bool
    file_format: str


@dataclass(frozen=True, slots=True)
class RenderConfigurationResult:
    previous: RenderSettingsData
    current: RenderSettingsData


@dataclass(frozen=True, slots=True)
class RenderPreviewResult:
    success: bool
    output_path: str
    resolution: tuple[int, int]
    engine: str
    duration_seconds: float
    file_size: int
    content_stats: Optional[RenderContentStats] = None
    errors: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RenderValidationResult:
    valid: bool
    output_path: str
    png_header_valid: bool
    dimensions: tuple[int, int]
    expected_dimensions: tuple[int, int]
    file_size: int
    active_camera_exists: bool
    expected_lights_exist: bool
    expected_objects_preserved: bool
    content_stats: Optional[RenderContentStats] = None
    errors: tuple[str, ...] = ()
