"""Canonical refinement models.

A semantic component from the general engine is refined into layered
geometry: a primary form carrying the mass and silhouette, secondary forms
carrying structure, and bounded tertiary details. Pure dataclasses -- no bpy,
no executable geometry, no free-form outlines.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import isfinite


Vector3 = tuple[float, float, float]


class FormLevel(str, Enum):
    """Explicit detail scales."""

    PRIMARY = "primary"      # mass, silhouette, proportion, taper, stance
    SECONDARY = "secondary"  # armor, housings, sockets, ribs, muscle masses
    TERTIARY = "tertiary"    # seams, vents, studs, small spikes, bands


class DetailBudget(str, Enum):
    DRAFT = "draft"                # primary only
    STANDARD = "standard"          # primary + secondary
    HIGH = "high"                  # primary + secondary + bounded tertiary
    PRESENTATION = "presentation"  # same safety limits, larger detail budget


class SectionProfile(str, Enum):
    """Allowlisted cross-section shapes; mirrors the loft tool enum."""

    CIRCULAR = "circular"
    ELLIPTICAL = "elliptical"
    ROUNDED_RECTANGULAR = "rounded_rectangular"
    LENS = "lens"
    HEXAGONAL = "hexagonal"
    TEARDROP = "teardrop"


class TransitionKind(str, Enum):
    """How two components are visually joined. Never a boolean operation."""

    COLLAR = "collar"        # ring around the junction
    SOCKET = "socket"        # parent-side recess the child seats into
    CUFF = "cuff"            # sleeve over the child near the junction
    TAPERED_JOINT = "tapered_joint"  # interpolating connector
    OVERLAP_SHELL = "overlap_shell"  # shell overlapping both sides


@dataclass(frozen=True, slots=True)
class LoftSection:
    """One cross-section of a swept form."""

    width: float
    height: float
    profile: SectionProfile
    offset: Vector3 = (0.0, 0.0, 0.0)
    roll_degrees: float = 0.0
    corner_radius: float = 0.0

    def __post_init__(self) -> None:
        for label, value in (("width", self.width), ("height", self.height)):
            if isinstance(value, bool) or not isfinite(float(value)) \
                    or not 0.001 <= float(value) <= 20:
                raise ValueError(f"section {label} is outside safe bounds")
        if len(self.offset) != 3 or any(
            isinstance(value, bool) or not isfinite(float(value))
            for value in self.offset
        ):
            raise ValueError("section offset must contain three finite numbers")
        if not -180 <= float(self.roll_degrees) <= 180:
            raise ValueError("section roll is outside safe bounds")
        if not 0 <= float(self.corner_radius) <= 1:
            raise ValueError("section corner radius is outside safe bounds")


@dataclass(frozen=True, slots=True)
class ShapeFeature:
    """A swept form: the primary mass or a secondary structural form."""

    feature_id: str
    component_id: str
    level: FormLevel
    semantic_role: str
    material_role: str
    sections: tuple[LoftSection, ...]
    axis: Vector3 = (0.0, 0.0, 1.0)
    length: float = 1.0
    origin: Vector3 = (0.0, 0.0, 0.0)
    sides: int = 16
    smooth: bool = True
    tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not 2 <= len(self.sections) <= 16:
            raise ValueError("a shape feature requires 2..16 sections")
        if not 6 <= int(self.sides) <= 32:
            raise ValueError("shape feature sides are outside safe bounds")
        if isinstance(self.length, bool) or not isfinite(float(self.length)) \
                or float(self.length) <= 0:
            raise ValueError("shape feature length must be positive")


@dataclass(frozen=True, slots=True)
class DetailFeature:
    """A bounded tertiary detail: seam, vent, stud, small spike, band."""

    feature_id: str
    component_id: str
    kind: str
    semantic_role: str
    material_role: str
    location: Vector3
    dimensions: Vector3
    rotation_degrees: Vector3 = (0.0, 0.0, 0.0)
    profile: SectionProfile = SectionProfile.ROUNDED_RECTANGULAR
    repeat_index: int = 0

    def __post_init__(self) -> None:
        if any(
            isinstance(value, bool) or not isfinite(float(value))
            or float(value) <= 0 for value in self.dimensions
        ):
            raise ValueError("detail dimensions must be positive and finite")


@dataclass(frozen=True, slots=True)
class TransitionFeature:
    """Geometry that makes two components read as one designed object."""

    feature_id: str
    parent_component_id: str
    child_component_id: str
    kind: TransitionKind
    location: Vector3
    dimensions: Vector3
    material_role: str
    profile: SectionProfile = SectionProfile.CIRCULAR
    rotation_degrees: Vector3 = (0.0, 0.0, 0.0)


@dataclass(frozen=True, slots=True)
class MembraneFeature:
    """A surface spanning between semantic struts.

    Wings, sails, and fins read as disconnected sticks without this: a swept
    cross-section cannot express a surface between two neighbouring parts.
    """

    feature_id: str
    component_ids: tuple[str, ...]
    outline: tuple[Vector3, ...]
    thickness: float
    material_role: str
    semantic_role: str = "membrane"

    def __post_init__(self) -> None:
        if not 3 <= len(self.outline) <= 16:
            raise ValueError("a membrane outline requires 3..16 points")
        if isinstance(self.thickness, bool) or not isfinite(float(self.thickness)) \
                or not 0 < float(self.thickness) <= 2:
            raise ValueError("membrane thickness is outside safe bounds")


@dataclass(frozen=True, slots=True)
class RefinedComponent:
    """One semantic component after refinement."""

    component_id: str
    semantic_role: str
    policy: str
    primary: ShapeFeature
    secondary: tuple[ShapeFeature, ...] = ()
    details: tuple[DetailFeature, ...] = ()

    @property
    def feature_count(self) -> int:
        return 1 + len(self.secondary) + len(self.details)


@dataclass(frozen=True, slots=True)
class RefinementSpecification:
    """The complete refinement plan for one object."""

    specification_id: str
    policy: str
    budget: DetailBudget
    components: tuple[RefinedComponent, ...]
    transitions: tuple[TransitionFeature, ...] = ()
    membranes: tuple[MembraneFeature, ...] = ()
    asymmetry_seed: int | None = None
    notes: tuple[str, ...] = ()

    @property
    def primary_count(self) -> int:
        return len(self.components)

    @property
    def secondary_count(self) -> int:
        return sum(len(item.secondary) for item in self.components)

    @property
    def tertiary_count(self) -> int:
        return sum(len(item.details) for item in self.components)

    @property
    def total_features(self) -> int:
        return (
            self.primary_count + self.secondary_count + self.tertiary_count
            + len(self.transitions) + len(self.membranes)
        )


@dataclass(frozen=True, slots=True)
class RefinementValidationResult:
    valid: bool
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SilhouetteFinding:
    """One deterministic silhouette observation."""

    view: str
    issue: str
    component_ids: tuple[str, ...]
    severity: float


@dataclass(frozen=True, slots=True)
class SilhouetteReport:
    views: tuple[str, ...]
    findings: tuple[SilhouetteFinding, ...] = ()
    occupancy: dict[str, float] = field(default_factory=dict)
    separation: dict[str, float] = field(default_factory=dict)
    # Deterministic geometry observations only.
    artistic_quality_assessed: bool = False

    @property
    def clean(self) -> bool:
        return not self.findings
