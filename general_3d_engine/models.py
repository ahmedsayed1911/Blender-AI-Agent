"""Canonical, Blender-independent semantic object models.

Describes *what parts an object has* and how they relate, before any
coordinates or Blender data exist. Pure dataclasses -- no bpy, no executable
geometry descriptions, no code strings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import isfinite


Vector3 = tuple[float, float, float]


class ObjectFamily(str, Enum):
    """Coarse presentation/behaviour class, not a hardcoded object list."""

    BLADED_TOOL = "bladed_tool"
    MECHANICAL_FIGURE = "mechanical_figure"
    VEHICLE = "vehicle"
    ARCHITECTURE = "architecture"
    CREATURE = "creature"
    PRODUCT = "product"
    CONTAINER = "container"


class GeometryHint(str, Enum):
    """Allowlisted shape families. Never a free-form geometry description."""

    BOX = "box"
    CYLINDER = "cylinder"
    SPHERE = "sphere"
    TAPERED = "tapered"
    BLADE = "blade"
    SHELL = "shell"
    DISC = "disc"
    TUBE = "tube"
    CONE = "cone"


class AttachmentKind(str, Enum):
    FRONT = "front"
    BACK = "back"
    TOP = "top"
    BOTTOM = "bottom"
    LEFT = "left"
    RIGHT = "right"
    RADIAL = "radial"
    CENTER = "center"


class SymmetryKind(str, Enum):
    NONE = "none"
    BILATERAL = "bilateral"
    RADIAL = "radial"


@dataclass(frozen=True, slots=True)
class SemanticComponent:
    """One named part of an object."""

    component_id: str
    semantic_role: str
    parent_id: str | None
    geometry_hint: GeometryHint
    attachment: AttachmentKind
    material_role: str
    # Proportions are relative to the object's overall size, resolved into
    # absolute dimensions by the layout stage.
    relative_size: Vector3
    relative_offset: Vector3 = (0.0, 0.0, 0.0)
    orientation: Vector3 = (0.0, 0.0, 0.0)
    symmetry_group: str | None = None
    mirror_sign: int = 0
    repeat_index: int = 0
    grounded: bool = False
    optional: bool = False
    tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for label, vector, positive in (
            ("relative_size", self.relative_size, True),
            ("relative_offset", self.relative_offset, False),
            ("orientation", self.orientation, False),
        ):
            if len(vector) != 3 or any(
                isinstance(value, bool) or not isfinite(float(value))
                or (positive and float(value) <= 0) for value in vector
            ):
                raise ValueError(f"{label} must contain three valid numbers")
        if self.mirror_sign not in (-1, 0, 1):
            raise ValueError("mirror_sign must be -1, 0, or 1")


@dataclass(frozen=True, slots=True)
class SemanticRelation:
    """A typed parent/child edge in the object graph."""

    relation_id: str
    parent_id: str
    child_id: str
    attachment: AttachmentKind


@dataclass(frozen=True, slots=True)
class SymmetryGroup:
    group_id: str
    kind: SymmetryKind
    member_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ObjectSpecification:
    """A complete semantic description of one generatable object."""

    object_id: str
    family: ObjectFamily
    description: str
    components: tuple[SemanticComponent, ...]
    relations: tuple[SemanticRelation, ...] = ()
    symmetry_groups: tuple[SymmetryGroup, ...] = ()
    overall_dimensions: Vector3 = (1.0, 1.0, 1.0)
    patterns_used: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()

    @property
    def root_id(self) -> str:
        roots = [c.component_id for c in self.components if c.parent_id is None]
        if len(roots) != 1:
            raise ValueError("object specification requires exactly one root")
        return roots[0]


@dataclass(frozen=True, slots=True)
class StructureValidationResult:
    valid: bool
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class StructuralQualityReport:
    """Deterministic structural findings only.

    This never asserts artistic quality; ``artistic_quality_assessed`` stays
    False because no deterministic metric here judges aesthetics.
    """

    structurally_valid: bool
    component_count: int
    max_depth: int
    grounded_component_count: int
    symmetry_group_count: int
    disconnected_component_ids: tuple[str, ...] = ()
    ground_penetration_ids: tuple[str, ...] = ()
    floating_component_ids: tuple[str, ...] = ()
    overlapping_component_ids: tuple[str, ...] = ()
    proportion_violation_ids: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    artistic_quality_assessed: bool = False
    limitations: tuple[str, ...] = (
        "procedural composition; not sculpted or production topology",
        "structural metrics only; artistic quality is not measured",
    )


@dataclass(frozen=True, slots=True)
class CameraFraming:
    """Deterministic presentation choice for a semantic subject."""

    preset: str
    view_direction: Vector3
    margin: float
    elevation_bias: float = 0.0
    notes: tuple[str, ...] = field(default_factory=tuple)
