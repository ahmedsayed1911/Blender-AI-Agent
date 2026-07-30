"""Reusable refinement policies.

A policy decides *how* a semantic role should be shaped -- which cross-section
to sweep, how it tapers along its length, what secondary forms it earns, and
which tertiary details suit it. Policies consume semantic roles and tags, so
a role like "limb" or "panel" is refined the same way whether it belongs to a
robot, a motorcycle, or a submarine. There is no policy per noun.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from general_3d_engine.models import ObjectFamily

from .models import SectionProfile

Curve = tuple[float, ...]


@dataclass(frozen=True, slots=True)
class RoleShape:
    """How one semantic role is swept."""

    profile: SectionProfile
    # Relative width/height at evenly spaced stations along the form.
    width_curve: Curve
    height_curve: Curve
    corner_radius: float = 0.0
    roll_degrees: float = 0.0
    # Secondary forms this role earns, as (suffix, scale, station, profile).
    secondary: tuple[tuple[str, float, float, SectionProfile], ...] = ()
    # None inherits the policy's detail kinds; an empty tuple means this role
    # takes no tertiary detail at all (a blade must stay clean).
    detail_kinds: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class RefinementPolicy:
    name: str
    default_shape: RoleShape
    role_shapes: dict[str, RoleShape] = field(default_factory=dict)
    detail_kinds: tuple[str, ...] = ()
    transition_kind: str = "collar"
    asymmetry_fraction: float = 0.0

    def shape_for(self, role: str, component_id: str = "") -> RoleShape:
        """Resolve most-specific first.

        The component id wins over the semantic role because it is more
        specific: a dragon claw carries the generic role ``ground_contact``
        but the id ``leg_front_left_claw``, and a claw must taper to a point
        rather than take the broad foot form. Longer keys are tried first so
        ``wing_shoulder`` beats ``wing``.
        """
        key = (role or "").lower()
        identifier = (component_id or "").lower()
        ordered = sorted(self.role_shapes, key=len, reverse=True)
        for token in ordered:
            if token in identifier:
                return self.role_shapes[token]
        if key in self.role_shapes:
            return self.role_shapes[key]
        for token in ordered:
            if token in key:
                return self.role_shapes[token]
        return self.default_shape


# --- shape vocabulary shared across policies --------------------------------

_TAPERED_LIMB = RoleShape(
    SectionProfile.ROUNDED_RECTANGULAR,
    width_curve=(0.82, 1.0, 0.96, 0.86, 0.74),
    height_curve=(0.82, 1.0, 0.96, 0.86, 0.74),
    corner_radius=0.55,
    secondary=(("plate", 0.62, 0.34, SectionProfile.ROUNDED_RECTANGULAR),),
    detail_kinds=("seam",),
)

_ARMOR_MASS = RoleShape(
    SectionProfile.ROUNDED_RECTANGULAR,
    width_curve=(0.86, 1.0, 1.02, 0.94, 0.8),
    height_curve=(0.9, 1.0, 1.0, 0.92, 0.82),
    corner_radius=0.45,
    secondary=(
        ("chestplate", 0.72, 0.66, SectionProfile.ROUNDED_RECTANGULAR),
        ("backhousing", 0.58, 0.3, SectionProfile.ROUNDED_RECTANGULAR),
    ),
    detail_kinds=("vent", "seam"),
)

_JOINT_BALL = RoleShape(
    SectionProfile.ELLIPTICAL,
    width_curve=(0.55, 1.0, 1.0, 0.55),
    height_curve=(0.55, 1.0, 1.0, 0.55),
    detail_kinds=(),
)

_ORGANIC_MASS = RoleShape(
    SectionProfile.ELLIPTICAL,
    width_curve=(0.55, 0.92, 1.05, 1.0, 0.82, 0.6),
    height_curve=(0.6, 0.95, 1.06, 0.98, 0.8, 0.58),
    secondary=(
        ("muscle", 0.66, 0.42, SectionProfile.ELLIPTICAL),
        ("flank", 0.54, 0.68, SectionProfile.ELLIPTICAL),
    ),
    detail_kinds=("ridge",),
)

_ORGANIC_LIMB = RoleShape(
    SectionProfile.ELLIPTICAL,
    width_curve=(1.15, 1.05, 0.8, 0.62, 0.55),
    height_curve=(1.18, 1.06, 0.78, 0.6, 0.54),
    secondary=(
        ("muscle", 0.92, 0.22, SectionProfile.ELLIPTICAL),
        ("joint", 0.72, 0.78, SectionProfile.ELLIPTICAL),
    ),
    detail_kinds=(),
)

_ORGANIC_TAPER = RoleShape(
    SectionProfile.ELLIPTICAL,
    width_curve=(1.28, 1.05, 0.86, 0.66, 0.46, 0.3),
    height_curve=(1.3, 1.06, 0.88, 0.68, 0.46, 0.3),
    secondary=(("sheath", 0.86, 0.22, SectionProfile.ELLIPTICAL),),
    detail_kinds=("ridge",),
)

_TAPERED_POINT = RoleShape(
    SectionProfile.ELLIPTICAL,
    width_curve=(1.0, 0.82, 0.55, 0.28, 0.06),
    height_curve=(1.0, 0.84, 0.58, 0.3, 0.06),
    detail_kinds=(),
)

_BROAD_FOOT = RoleShape(
    SectionProfile.ELLIPTICAL,
    width_curve=(0.7, 1.0, 1.05, 0.95),
    height_curve=(0.6, 0.9, 0.95, 0.7),
    detail_kinds=(),
)

_CURVED_HORN = RoleShape(
    SectionProfile.ELLIPTICAL,
    width_curve=(1.0, 0.78, 0.55, 0.34, 0.16, 0.05),
    height_curve=(1.0, 0.8, 0.57, 0.35, 0.16, 0.05),
    secondary=(("root", 1.25, 0.08, SectionProfile.ELLIPTICAL),),
    detail_kinds=(),
)

_SKULL = RoleShape(
    SectionProfile.TEARDROP,
    # Broad cranium at the neck, narrowing through the cheeks into a muzzle.
    width_curve=(0.78, 1.08, 1.12, 0.92, 0.7, 0.52),
    height_curve=(0.86, 1.12, 1.06, 0.8, 0.6, 0.46),
    secondary=(
        ("brow", 0.72, 0.68, SectionProfile.ROUNDED_RECTANGULAR),
        ("cheek", 0.78, 0.4, SectionProfile.ELLIPTICAL),
        ("muzzle", 0.6, 0.86, SectionProfile.TEARDROP),
    ),
    detail_kinds=("ridge",),
)

_BLADE = RoleShape(
    SectionProfile.LENS,
    width_curve=(1.0, 0.99, 0.96, 0.9, 0.62, 0.06),
    height_curve=(1.0, 0.96, 0.88, 0.76, 0.46, 0.05),
    secondary=(("fuller", 0.34, 0.45, SectionProfile.LENS),),
    detail_kinds=(),  # a blade stays clean
)

_GRIP = RoleShape(
    SectionProfile.ELLIPTICAL,
    width_curve=(0.92, 1.0, 0.96, 1.0, 0.92),
    height_curve=(0.92, 1.0, 0.96, 1.0, 0.92),
    detail_kinds=("wrap",),
)

_GUARD = RoleShape(
    SectionProfile.HEXAGONAL,
    width_curve=(0.55, 1.0, 1.0, 0.55),
    height_curve=(0.7, 1.0, 1.0, 0.7),
    detail_kinds=("band",),
)

_HULL = RoleShape(
    SectionProfile.TEARDROP,
    width_curve=(0.3, 0.72, 1.0, 1.02, 0.86, 0.58),
    height_curve=(0.28, 0.66, 0.98, 1.0, 0.84, 0.55),
    secondary=(
        ("spine", 0.5, 0.62, SectionProfile.ROUNDED_RECTANGULAR),
        ("underplate", 0.62, 0.4, SectionProfile.ROUNDED_RECTANGULAR),
    ),
    detail_kinds=("vent", "seam"),
)

_WING = RoleShape(
    SectionProfile.LENS,
    width_curve=(1.0, 0.92, 0.78, 0.58, 0.34),
    height_curve=(1.0, 0.86, 0.7, 0.5, 0.26),
    secondary=(("leadingedge", 0.4, 0.2, SectionProfile.LENS),),
    detail_kinds=("seam",),
)

_NOZZLE = RoleShape(
    SectionProfile.CIRCULAR,
    width_curve=(0.7, 1.0, 0.9, 1.05),
    height_curve=(0.7, 1.0, 0.9, 1.05),
    detail_kinds=("band",),
)

_WALL = RoleShape(
    SectionProfile.ROUNDED_RECTANGULAR,
    # Near-zero corner radius keeps masonry planar; stepped stations give the
    # wall a base batter and a capping course instead of a smooth taper.
    width_curve=(1.08, 1.0, 1.0, 1.0, 1.06),
    height_curve=(1.08, 1.0, 1.0, 1.0, 1.06),
    corner_radius=0.0,
    secondary=(("ledge", 1.12, 0.9, SectionProfile.ROUNDED_RECTANGULAR),),
    detail_kinds=("crenel",),
)

_TOWER = RoleShape(
    SectionProfile.HEXAGONAL,
    # Stepped, faceted masonry: a wider plinth, a straight shaft, and a
    # corbelled head. A rounded profile melted towers into stacked rings.
    width_curve=(1.12, 1.0, 0.99, 0.98, 1.05),
    height_curve=(1.12, 1.0, 0.99, 0.98, 1.05),
    corner_radius=0.0,
    secondary=(("stringcourse", 1.1, 0.55, SectionProfile.HEXAGONAL),),
    detail_kinds=("crenel",),
)

_ROOF = RoleShape(
    SectionProfile.HEXAGONAL,
    # A sharp faceted spire: an eaves overhang then a straight run to a point.
    width_curve=(1.22, 1.0, 0.62, 0.28, 0.04),
    height_curve=(1.22, 1.0, 0.62, 0.28, 0.04),
    corner_radius=0.0,
    detail_kinds=(),
)


MECHANICAL = RefinementPolicy(
    name="mechanical",
    default_shape=_TAPERED_LIMB,
    role_shapes={
        "body_mass": _ARMOR_MASS, "chest_mass": _ARMOR_MASS,
        "torso": _ARMOR_MASS, "hull": _HULL, "fuselage": _HULL,
        "pelvis": _ARMOR_MASS, "head": _ARMOR_MASS,
        "joint": _JOINT_BALL, "socket": _JOINT_BALL,
        "wing": _WING, "fin": _WING, "blade": _WING,
        "engine": _NOZZLE, "thruster": _NOZZLE, "nozzle": _NOZZLE,
        "wheel": _NOZZLE,
        "locomotion": _TAPERED_LIMB, "limb": _TAPERED_LIMB,
        "arm": _TAPERED_LIMB, "leg": _TAPERED_LIMB,
        "cockpit": RoleShape(
            SectionProfile.TEARDROP,
            width_curve=(0.6, 1.0, 0.94, 0.6),
            height_curve=(0.5, 1.0, 0.92, 0.55),
        ),
    },
    detail_kinds=("vent", "seam", "stud"),
    transition_kind="collar",
    asymmetry_fraction=0.04,
)

BLADED = RefinementPolicy(
    name="bladed",
    default_shape=_GRIP,
    role_shapes={
        "blade": _BLADE, "edge": _BLADE, "head": _BLADE,
        "guard": _GUARD, "crossguard": _GUARD,
        "grip": _GRIP, "handle": _GRIP, "haft": _GRIP,
        "pommel": RoleShape(
            SectionProfile.ELLIPTICAL,
            width_curve=(0.5, 1.0, 1.0, 0.55),
            height_curve=(0.5, 1.0, 1.0, 0.55),
            detail_kinds=("band",),
        ),
    },
    detail_kinds=("band", "wrap"),
    transition_kind="collar",
    asymmetry_fraction=0.0,
)

ORGANIC = RefinementPolicy(
    name="organic",
    default_shape=_ORGANIC_LIMB,
    role_shapes={
        "body_mass": _ORGANIC_MASS, "chest_mass": _ORGANIC_MASS,
        "rear_mass": _ORGANIC_MASS, "torso": _ORGANIC_MASS,
        "head_identity": _SKULL, "head": _SKULL, "identity": _SKULL,
        "jaw": RoleShape(
            SectionProfile.TEARDROP,
            width_curve=(0.9, 1.0, 0.8, 0.5),
            height_curve=(0.8, 1.0, 0.72, 0.4),
        ),
        "neck_connection": _ORGANIC_TAPER, "neck": _ORGANIC_TAPER,
        "tail_silhouette": _ORGANIC_TAPER, "tail": _ORGANIC_TAPER,
        "locomotion": _ORGANIC_LIMB, "lower_limb": _ORGANIC_LIMB,
        "ground_contact": _BROAD_FOOT,
        "paw": _BROAD_FOOT, "foot": _BROAD_FOOT,
        "claw": _TAPERED_POINT, "talon": _TAPERED_POINT,
        "tooth": _TAPERED_POINT, "spike": _TAPERED_POINT,
        "horn_silhouette": _CURVED_HORN, "horn": _CURVED_HORN,
        "dorsal_silhouette": RoleShape(
            SectionProfile.LENS,
            width_curve=(1.0, 0.78, 0.5, 0.12),
            height_curve=(1.0, 0.8, 0.52, 0.12),
        ),
        "wing_silhouette": _WING,
        "vision": RoleShape(
            SectionProfile.ELLIPTICAL,
            width_curve=(0.6, 1.0, 1.0, 0.6),
            height_curve=(0.6, 1.0, 1.0, 0.6),
        ),
    },
    detail_kinds=("ridge", "spike"),
    transition_kind="tapered_joint",
    asymmetry_fraction=0.07,
)

ARCHITECTURAL = RefinementPolicy(
    name="architectural",
    default_shape=_WALL,
    role_shapes={
        "foundation": RoleShape(
            SectionProfile.ROUNDED_RECTANGULAR,
            width_curve=(1.14, 1.06, 1.0, 1.0),
            height_curve=(1.14, 1.06, 1.0, 1.0),
            corner_radius=0.0,
            secondary=(("plinth", 1.1, 0.2, SectionProfile.ROUNDED_RECTANGULAR),),
            detail_kinds=(),
        ),
        "wall_section": _WALL, "wall": _WALL,
        "tower": _TOWER, "turret": _TOWER, "corner_turret": _TOWER,
        "roof": _ROOF, "roof_section": _ROOF, "battlement": _WALL,
        "opening": RoleShape(
            SectionProfile.ROUNDED_RECTANGULAR,
            width_curve=(1.0, 0.86, 0.82, 0.82),
            height_curve=(1.0, 0.9, 0.86, 0.86),
            corner_radius=0.0,
            secondary=(("surround", 1.22, 0.12, SectionProfile.ROUNDED_RECTANGULAR),),
            detail_kinds=(),
        ),
        "gate": RoleShape(
            SectionProfile.ROUNDED_RECTANGULAR,
            width_curve=(1.0, 0.86, 0.82, 0.82),
            height_curve=(1.0, 0.9, 0.86, 0.86),
            corner_radius=0.0,
            secondary=(("surround", 1.22, 0.12, SectionProfile.ROUNDED_RECTANGULAR),),
            detail_kinds=(),
        ),
    },
    detail_kinds=("crenel", "band"),
    transition_kind="overlap_shell",
    asymmetry_fraction=0.05,
)

POLICIES = {
    policy.name: policy
    for policy in (MECHANICAL, BLADED, ORGANIC, ARCHITECTURAL)
}

_FAMILY_POLICY = {
    ObjectFamily.MECHANICAL_FIGURE: "mechanical",
    ObjectFamily.VEHICLE: "mechanical",
    ObjectFamily.PRODUCT: "mechanical",
    ObjectFamily.CONTAINER: "mechanical",
    ObjectFamily.BLADED_TOOL: "bladed",
    ObjectFamily.CREATURE: "organic",
    ObjectFamily.ARCHITECTURE: "architectural",
}


def select_policy(family: ObjectFamily | str) -> RefinementPolicy:
    """Choose a reusable policy from the semantic family."""
    if isinstance(family, str):
        try:
            family = ObjectFamily(family)
        except ValueError:
            return MECHANICAL
    return POLICIES[_FAMILY_POLICY.get(family, "mechanical")]


def policy_by_name(name: str) -> RefinementPolicy:
    return POLICIES.get((name or "").lower(), MECHANICAL)
