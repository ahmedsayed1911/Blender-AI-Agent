"""Semantic articulation readiness.

Refinement produces many owned meshes, most of which are decorative. Motion
must be driven by a small set of *semantic* joints, not by every panel and
seam. This module derives an explicit articulation map from placed components
and reports whether a subject is structurally ready to be animated.

Pure Python: no bpy, no Blender data paths, no keyframes. It only describes
which semantic regions may move and within what bounds.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

Vector3 = tuple[float, float, float]


class JointKind(str, Enum):
    ROOT = "root"
    HINGE = "hinge"                    # knee, elbow: one axis, one direction
    BALL_LIMITED = "ball_limited"      # hip, shoulder: bounded cone
    YAW_PITCH = "yaw_pitch"            # head, neck
    SEGMENTED_CHAIN = "segmented_chain"  # tail, neck chain
    WING_SHOULDER = "wing_shoulder"
    WING_ELBOW = "wing_elbow"


# Semantic regions a joint may drive. A rule matches on whole name *tokens*,
# never on raw substrings: substring matching read a tower's "ledge_upper" as
# a hip and a robot's "upper_arm" as a wing. Each pattern is a set of tokens
# that must all be present, and the pattern matching the most tokens wins, so
# ("wing", "arm") beats ("arm",) without either needing to know about dragons.
_REGION_RULES: tuple[tuple[str, JointKind, tuple[tuple[str, ...], ...]], ...] = (
    ("root", JointKind.ROOT, (
        ("torso",), ("hull",), ("body", "mass"), ("foundation",),
    )),
    ("pelvis", JointKind.BALL_LIMITED, (("pelvis",), ("rear", "mass"))),
    ("chest", JointKind.BALL_LIMITED, (("chest", "mass"),)),
    ("neck", JointKind.SEGMENTED_CHAIN, (("neck",),)),
    ("head", JointKind.YAW_PITCH, (("head",), ("skull",), ("jaw",))),
    # A spaceship's "tail_fin" is a fixed surface, not a tail chain.
    ("tail", JointKind.SEGMENTED_CHAIN, (
        ("tail", "segment"), ("tail", "silhouette"),
    )),
    # The upper arm is driven by the shoulder; the forearm by the elbow.
    ("shoulder", JointKind.BALL_LIMITED, (
        ("shoulder", "joint"), ("shoulder", "armor"), ("upper", "arm"),
    )),
    ("elbow", JointKind.HINGE, (("elbow", "joint"), ("forearm",))),
    ("wrist", JointKind.HINGE, (("wrist",), ("hand",))),
    # Two producers name limbs differently: the general engine uses
    # thigh/shin, the anatomy engine uses leg_*_upper / leg_*_lower.
    ("hip", JointKind.BALL_LIMITED, (
        ("hip", "joint"), ("thigh",), ("leg", "upper"), ("locomotion",),
    )),
    ("knee", JointKind.HINGE, (
        ("knee", "joint"), ("shin",), ("leg", "lower"), ("lower", "limb"),
    )),
    ("ankle", JointKind.HINGE, (
        ("foot",), ("paw",), ("claw",), ("ground", "contact"),
    )),
    ("wing_root", JointKind.WING_SHOULDER, (("wing", "shoulder"),)),
    ("wing_arm", JointKind.WING_ELBOW, (("wing", "arm"),)),
    ("wing_tip", JointKind.WING_ELBOW, (("wing", "membrane"),)),
)

# Bounded rotation limits in degrees, per joint kind.
_LIMITS: dict[JointKind, tuple[float, float, float]] = {
    # The root carries whole-subject orientation. Pitch and roll stay small --
    # a body that pitches far reads as broken -- but yaw must be free enough
    # for the subject to turn, which locomotion and any body sweep require.
    JointKind.ROOT: (12.0, 12.0, 45.0),
    JointKind.HINGE: (0.0, 62.0, 0.0),
    JointKind.BALL_LIMITED: (26.0, 34.0, 22.0),
    JointKind.YAW_PITCH: (18.0, 24.0, 30.0),
    JointKind.SEGMENTED_CHAIN: (10.0, 16.0, 20.0),
    JointKind.WING_SHOULDER: (58.0, 26.0, 20.0),
    JointKind.WING_ELBOW: (44.0, 20.0, 16.0),
}

# A subject with no internal articulation expresses motion through its whole
# body: a spaceship banks, a sword turns in a reveal. Its root is therefore
# allowed the range a torso is not.
WHOLE_BODY_FAMILIES = frozenset({
    "vehicle", "bladed_tool", "product", "container", "architecture",
})
FREE_BODY_ROOT_LIMITS: Vector3 = (35.0, 30.0, 180.0)


@dataclass(frozen=True, slots=True)
class SemanticJoint:
    joint_id: str
    region: str
    kind: JointKind
    parent_region: str | None
    pivot: Vector3
    # Component ids this joint moves. Decorative parts ride along with their
    # region rather than becoming joints themselves.
    member_ids: tuple[str, ...]
    rotation_limits_degrees: Vector3
    side: str = "center"

    @property
    def member_count(self) -> int:
        return len(self.member_ids)


@dataclass(frozen=True, slots=True)
class ArticulationSpecification:
    subject_id: str
    family: str
    joints: tuple[SemanticJoint, ...]
    root_region: str = "root"
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def regions(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(joint.region for joint in self.joints))

    def joint_for(self, region: str, side: str = "center"):
        for joint in self.joints:
            if joint.region == region and joint.side == side:
                return joint
        return None


@dataclass(frozen=True, slots=True)
class ArticulationReadiness:
    ready: bool
    subject_id: str
    joint_count: int
    driven_components: int
    total_components: int
    missing_regions: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def driven_fraction(self) -> float:
        return round(self.driven_components / max(1, self.total_components), 3)


# What each family must have before it can be animated meaningfully.
REQUIRED_REGIONS = {
    "mechanical_figure": (
        "root", "pelvis", "hip", "knee", "ankle", "shoulder", "elbow", "head",
    ),
    "creature": ("root", "head", "tail", "hip", "knee", "ankle"),
    "vehicle": ("root",),
    "bladed_tool": ("root",),
    "architecture": ("root",),
    "product": ("root",),
    "container": ("root",),
}


def _tokens(component) -> frozenset[str]:
    """Name tokens of a component, from both its role and its id."""
    raw = f"{component.semantic_role}_{component.component_id}".lower()
    parts = "".join(char if char.isalnum() else " " for char in raw).split()
    return frozenset(part for part in parts if not part.isdigit())


def _side_of(tokens: frozenset[str]) -> str:
    """Which limb a component belongs to.

    A quadruped's front and back legs must not collapse into one hip, so the
    side carries the column when the name declares one.
    """
    lateral = (
        "left" if "left" in tokens
        else "right" if "right" in tokens else None
    )
    if lateral is None:
        return "center"
    column = (
        "front" if "front" in tokens
        else "back" if {"back", "rear"} & tokens else None
    )
    return f"{column}_{lateral}" if column else lateral


def _lateral_of(side: str) -> str | None:
    if side.endswith("left"):
        return "left"
    return "right" if side.endswith("right") else None


def _match_region(tokens: frozenset[str]) -> tuple[str, JointKind] | None:
    best: tuple[int, str, JointKind] | None = None
    for region, kind, patterns in _REGION_RULES:
        for pattern in patterns:
            if not all(token in tokens for token in pattern):
                continue
            # The most specific pattern wins: ("wing", "arm") beats ("arm",).
            if best is None or len(pattern) > best[0]:
                best = (len(pattern), region, kind)
    return (best[1], best[2]) if best else None


def build_articulation(
    nodes, *, subject_id: str, family: str,
) -> ArticulationSpecification:
    """Derive semantic joints from placed components."""
    grouped: dict[tuple[str, str], list] = {}
    kinds: dict[str, JointKind] = {}
    for node in nodes:
        tokens = _tokens(node)
        matched = _match_region(tokens)
        if matched is None:
            continue
        region, kind = matched
        kinds[region] = kind
        grouped.setdefault((region, _side_of(tokens)), []).append(node)

    # The root is a structural fact, not a naming one: a sword's "grip" and a
    # lamp's "base" carry their whole subject just as a torso does. When no id
    # matched the root vocabulary, the parentless components are the root.
    if "root" not in kinds:
        parentless = [node for node in nodes if node.parent_id is None]
        if parentless:
            kinds["root"] = JointKind.ROOT
            grouped.setdefault(("root", "center"), []).extend(parentless)

    joints = []
    for (region, side), members in sorted(grouped.items()):
        kind = kinds[region]
        # The pivot is the attachment of the highest member, falling back to
        # the region centroid so a joint always has a defined origin.
        anchored = [m for m in members if m.attachment_point is not None]
        if anchored:
            source = min(anchored, key=lambda m: m.location[2])
            pivot = tuple(float(v) for v in source.attachment_point)
        else:
            pivot = tuple(
                sum(m.location[axis] for m in members) / len(members)
                for axis in range(3)
            )
        parent = (
            None if kind is JointKind.ROOT
            else _parent_region(region, set(kinds))
        )
        limits = _LIMITS[kind]
        if kind is JointKind.ROOT and family in WHOLE_BODY_FAMILIES:
            limits = FREE_BODY_ROOT_LIMITS
        joints.append(SemanticJoint(
            joint_id=f"{region}_{side}",
            region=region, kind=kind, parent_region=parent,
            pivot=pivot,
            member_ids=tuple(sorted(m.component_id for m in members)),
            rotation_limits_degrees=limits,
            side=side,
        ))
    return ArticulationSpecification(
        subject_id=subject_id, family=family, joints=tuple(joints),
        notes=(
            "Decorative parts ride their region; they are not joints.",
            "Rotation limits are bounded per joint kind.",
        ),
    )


_PARENT_REGION = {
    "pelvis": "root", "chest": "root", "neck": "chest", "head": "neck",
    "tail": "pelvis", "shoulder": "chest", "elbow": "shoulder",
    "wrist": "elbow", "hip": "pelvis", "knee": "hip", "ankle": "knee",
    "wing_root": "chest", "wing_arm": "wing_root", "wing_tip": "wing_arm",
}


def _parent_region(region: str, present: set[str]) -> str:
    """Nearest ancestor region that this subject actually has.

    A robot has shoulders but no separate chest mass, so its shoulders hang
    off the root. Naming a parent that does not exist would leave a dangling
    link for whatever later drives these joints.
    """
    current = region
    for _ in range(len(_PARENT_REGION) + 1):
        current = _PARENT_REGION.get(current, "root")
        if current in present or current == "root":
            return current
    return "root"


def _mirror_side(side: str) -> str:
    lateral = _lateral_of(side)
    return side[: -len(lateral)] + (
        "right" if lateral == "left" else "left"
    ) if lateral else side


# Descending chains: a leg's pivots must step downward for the limb to bend
# the way the geometry implies.
_DESCENDING_CHAINS = (("hip", "knee", "ankle"), ("shoulder", "elbow", "wrist"))


def _pivot_findings(specification: ArticulationSpecification) -> list[str]:
    """Geometric checks on where the joints actually sit."""
    joints = specification.joints
    if not joints:
        return []
    findings: list[str] = []
    spread = max(
        max(joint.pivot[axis] for joint in joints)
        - min(joint.pivot[axis] for joint in joints)
        for axis in range(3)
    )
    tolerance = max(1e-3, spread * .02)
    by_key = {(joint.region, joint.side): joint for joint in joints}

    for joint in joints:
        if _lateral_of(joint.side) != "left":
            continue
        mirror = by_key.get((joint.region, _mirror_side(joint.side)))
        if mirror is None:
            continue
        # Left and right must be genuinely apart across the subject...
        if abs(joint.pivot[1] - mirror.pivot[1]) <= tolerance:
            findings.append(f"{joint.region} pivots are not laterally separated")
        # ...and otherwise aligned, or the limbs swing on inconsistent axes.
        if any(
            abs(joint.pivot[axis] - mirror.pivot[axis]) > tolerance
            for axis in (0, 2)
        ):
            findings.append(f"{joint.region} pivots are not mirrored")

    # A limb chain that does not descend cannot bend as its geometry implies.
    for chain in _DESCENDING_CHAINS:
        for side in {joint.side for joint in joints}:
            heights = [
                by_key[(region, side)].pivot[2]
                for region in chain if (region, side) in by_key
            ]
            if len(heights) >= 2 and any(
                later > earlier + tolerance
                for earlier, later in zip(heights, heights[1:])
            ):
                findings.append(f"{chain[0]} chain does not descend on {side}")

    # Feet carry the subject's weight: they must share one contact height.
    contacts = [joint.pivot[2] for joint in joints if joint.region == "ankle"]
    if len(contacts) >= 2 and max(contacts) - min(contacts) > tolerance:
        findings.append("foot contact heights are inconsistent")
    return findings


def evaluate_articulation(
    specification: ArticulationSpecification, total_components: int,
) -> ArticulationReadiness:
    """Report whether a subject can be animated meaningfully."""
    required = REQUIRED_REGIONS.get(specification.family, ("root",))
    present = set(specification.regions)
    missing = tuple(region for region in required if region not in present)

    driven = len({
        member for joint in specification.joints for member in joint.member_ids
    })
    warnings = []
    if driven > total_components:
        warnings.append("joint membership exceeds component count")
    for joint in specification.joints:
        if not joint.member_ids:
            warnings.append(f"{joint.joint_id} drives nothing")
        if any(limit < 0 for limit in joint.rotation_limits_degrees):
            warnings.append(f"{joint.joint_id} has a negative limit")

    # Any limb that exists on one side only cannot produce symmetric motion.
    # This is a structural fact, so it is checked for every family rather than
    # for bipeds specifically.
    for region in present:
        laterals = {
            _lateral_of(joint.side) for joint in specification.joints
            if joint.region == region
        } - {None}
        if laterals and laterals != {"left", "right"}:
            warnings.append(f"{region} is not bilateral")

    warnings.extend(_pivot_findings(specification))

    return ArticulationReadiness(
        ready=not missing and not warnings,
        subject_id=specification.subject_id,
        joint_count=len(specification.joints),
        driven_components=driven,
        total_components=total_components,
        missing_regions=missing,
        warnings=tuple(dict.fromkeys(warnings)),
    )
