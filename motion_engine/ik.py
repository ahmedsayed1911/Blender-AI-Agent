"""Bounded semantic inverse kinematics.

A deterministic two-bone solver over the articulation chains the subject
already declares -- hip/knee/ankle, shoulder/elbow/wrist. It computes joint
*angles* in pure Python before any keyframe exists; it never creates a Blender
constraint, an IK target object, or a rig. Nothing here is planner-supplied:
the chains come from the articulation map and the targets from measured
contact.

The solve is planar. Knees and elbows are hinges that turn on one axis, so a
limb's reachable set is a plane in its parent's frame, which is exactly what a
two-bone solution needs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import acos, atan2, cos, degrees, hypot, radians, sin

from .kinematics import Matrix4, Vector3, multiply, rotation_about, transform_point

# A limb may never be solved perfectly straight: a locked-out knee has no
# bend direction and the next frame's solve becomes ambiguous.
MAX_EXTENSION = .995
MIN_COMPRESSION = .04


@dataclass(frozen=True, slots=True)
class IKChainSpecification:
    """One solvable limb, named by the regions it spans."""

    chain_id: str
    root_region: str          # hip / shoulder
    middle_region: str        # knee / elbow
    end_region: str           # ankle / wrist
    side: str
    upper_length: float
    lower_length: float
    # Rotation axis index the hinge turns on, and which sign bends it.
    axis: int = 1
    bend_sign: float = 1.0

    def __post_init__(self) -> None:
        if self.upper_length <= 1e-6 or self.lower_length <= 1e-6:
            raise ValueError(f"{self.chain_id} has a degenerate segment length")
        if self.axis not in (0, 1, 2):
            raise ValueError("IK axis must be 0, 1 or 2")

    @property
    def reach(self) -> float:
        return self.upper_length + self.lower_length

    @property
    def minimum_reach(self) -> float:
        return abs(self.upper_length - self.lower_length)


@dataclass(frozen=True, slots=True)
class IKTarget:
    chain_id: str
    frame: int
    position: Vector3
    weight: float = 1.0


@dataclass(frozen=True, slots=True)
class IKSolveResult:
    chain_id: str
    frame: int
    root_degrees: float
    middle_degrees: float
    # How far the solved end effector still sits from the target.
    residual: float
    # Rotation that swings the limb's plane onto the target. A hinge knee
    # cannot reach sideways, so without this any lateral offset is simply
    # unreachable and shows up as permanent residual.
    aim_degrees: float = 0.0
    clamped_reach: bool = False
    clamped_limit: bool = False
    note: str = ""

    @property
    def solved(self) -> bool:
        return not (self.clamped_reach or self.clamped_limit)


@dataclass(frozen=True, slots=True)
class IKValidationReport:
    chains: int
    solves: int
    reach_clamps: int
    limit_clamps: int
    max_residual: float
    mean_residual: float
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def clean(self) -> bool:
        return self.reach_clamps == 0 and self.limit_clamps == 0


def invert_rigid(matrix: Matrix4) -> Matrix4:
    """Inverse of a rotation+translation matrix, without a general solver."""
    rotation = [[matrix[row][column] for column in range(3)] for row in range(3)]
    translation = [matrix[row][3] for row in range(3)]
    # R^-1 = R^T for a rotation; t' = -R^T t.
    inverse_translation = [
        -sum(rotation[row][column] * translation[row] for row in range(3))
        for column in range(3)
    ]
    return tuple(  # type: ignore[return-value]
        (
            rotation[0][row], rotation[1][row], rotation[2][row],
            inverse_translation[row],
        )
        for row in range(3)
    ) + ((0.0, 0.0, 0.0, 1.0),)


def solve_two_bone(
    chain: IKChainSpecification, *, origin: Vector3, target: Vector3,
    rest_direction: Vector3 = (0.0, 0.0, -1.0),
    limits: tuple[float, float] | None = None,
    aim_limit: float = 0.0,
) -> IKSolveResult:
    """Angles that place the chain's end effector on ``target``.

    ``origin`` and ``target`` are in the chain's solving frame -- normally the
    parent joint's local frame, where the limb hangs along ``rest_direction``.
    Returns the root and middle rotations in degrees about the chain's axis.
    """
    # Work in the plane spanned by the rest direction and the target offset.
    offset = tuple(target[index] - origin[index] for index in range(3))
    # Swing the limb plane onto the target first. For a pitch hinge the plane
    # is XZ, so lateral error lives on Y; folding it into the in-plane
    # distance and reporting the aim angle lets the hip absorb it.
    aim_degrees = 0.0
    if aim_limit > 0.0 and chain.axis == 1:
        lateral, forward = offset[1], offset[0]
        if abs(lateral) > 1e-9:
            aim = degrees(atan2(lateral, forward if abs(forward) > 1e-9 else 1e-9))
            aim_degrees = _wrap(aim)
            if abs(aim_degrees) > aim_limit:
                aim_degrees = max(-aim_limit, min(aim_limit, aim_degrees))
            # Whatever the aim reached, the rest is in-plane distance.
            planar = hypot(forward, lateral)
            offset = (planar, 0.0, offset[2])
    # For an axis-1 (pitch) hinge the plane is XZ; axis 0 uses YZ, axis 2 XY.
    if chain.axis == 1:
        plane = (offset[0], offset[2])
        rest = (rest_direction[0], rest_direction[2])
    elif chain.axis == 0:
        plane = (offset[1], offset[2])
        rest = (rest_direction[1], rest_direction[2])
    else:
        plane = (offset[0], offset[1])
        rest = (rest_direction[0], rest_direction[1])

    distance = hypot(plane[0], plane[1])
    clamped_reach = False
    note = ""
    upper, lower = chain.upper_length, chain.lower_length
    maximum = chain.reach * MAX_EXTENSION
    minimum = max(chain.minimum_reach + MIN_COMPRESSION * chain.reach, 1e-4)
    if distance > maximum:
        clamped_reach, note = True, "target beyond reach; clamped to maximum"
        distance = maximum
    elif distance < minimum:
        clamped_reach, note = True, "target inside minimum reach; clamped"
        distance = minimum
    if distance <= 1e-9:
        return IKSolveResult(
            chain.chain_id, 0, 0.0, 0.0, aim_degrees=aim_degrees,
            residual=0.0, clamped_reach=True,
            note="degenerate target at the joint origin",
        )

    # Law of cosines: interior angle at the middle joint, and the offset of
    # the upper segment from the origin-to-target line.
    def safe_acos(value: float) -> float:
        return acos(max(-1.0, min(1.0, value)))

    interior = safe_acos(
        (upper * upper + lower * lower - distance * distance)
        / (2.0 * upper * lower)
    )
    offset_angle = safe_acos(
        (upper * upper + distance * distance - lower * lower)
        / (2.0 * upper * distance)
    )

    # Where the target sits relative to the limb's rest direction.
    target_angle = atan2(plane[0], plane[1])
    rest_angle = atan2(rest[0], rest[1])
    aim = target_angle - rest_angle

    bend = (3.141592653589793 - interior) * chain.bend_sign
    root_angle = aim - offset_angle * chain.bend_sign

    # Wrap to [-180, 180]: an unwrapped -369 is the same pose as -9 but
    # trips every joint-limit and angular-velocity check downstream.
    root_degrees = _wrap(degrees(root_angle))
    middle_degrees = _wrap(degrees(bend))

    clamped_limit = False
    if limits is not None:
        root_limit, middle_limit = limits
        if abs(root_degrees) > root_limit:
            root_degrees = max(-root_limit, min(root_limit, root_degrees))
            clamped_limit = True
        if abs(middle_degrees) > middle_limit:
            middle_degrees = max(-middle_limit, min(middle_limit, middle_degrees))
            clamped_limit = True
        if clamped_limit and not note:
            note = "solution exceeded a semantic joint limit; clamped"

    residual = _residual(
        chain, origin, target, root_degrees, middle_degrees, rest_direction
    )
    return IKSolveResult(
        chain.chain_id, 0, round(root_degrees, 6), round(middle_degrees, 6),
        aim_degrees=round(aim_degrees, 6), residual=round(residual, 6),
        clamped_reach=clamped_reach, clamped_limit=clamped_limit, note=note,
    )


def _wrap(value: float) -> float:
    """Fold an angle into [-180, 180]."""
    wrapped = (value + 180.0) % 360.0 - 180.0
    return -180.0 if wrapped == 180.0 else wrapped


def _axis_vector(axis: int, degrees_value: float) -> Vector3:
    value = [0.0, 0.0, 0.0]
    value[axis] = degrees_value
    return tuple(value)  # type: ignore[return-value]


def forward_two_bone(
    chain: IKChainSpecification, origin: Vector3, root_degrees: float,
    middle_degrees: float, rest_direction: Vector3 = (0.0, 0.0, -1.0),
) -> Vector3:
    """Where the end effector lands for a given pair of angles.

    Used to verify a solve rather than trusting the trigonometry.
    """
    length = hypot(*[rest_direction[i] for i in range(3)]) or 1.0
    unit = tuple(component / length for component in rest_direction)
    knee_rest = tuple(
        origin[index] + unit[index] * chain.upper_length for index in range(3)
    )
    end_rest = tuple(
        origin[index] + unit[index] * chain.reach for index in range(3)
    )
    root_matrix = rotation_about(origin, _axis_vector(chain.axis, root_degrees))
    knee = transform_point(root_matrix, knee_rest)
    middle_matrix = multiply(
        root_matrix, rotation_about(knee_rest, _axis_vector(chain.axis, middle_degrees))
    )
    return transform_point(middle_matrix, end_rest)


def _residual(chain, origin, target, root_degrees, middle_degrees, rest_direction):
    solved = forward_two_bone(
        chain, origin, root_degrees, middle_degrees, rest_direction
    )
    return hypot(
        hypot(solved[0] - target[0], solved[1] - target[1]),
        solved[2] - target[2],
    )


def build_chains(articulation, *, kind: str = "leg") -> tuple[IKChainSpecification, ...]:
    """Derive solvable chains from the articulation map.

    Only chains whose three regions all exist are returned, so a subject
    without knees simply has no leg chains rather than a broken one.
    """
    triples = {
        "leg": ("hip", "knee", "ankle"),
        "arm": ("shoulder", "elbow", "wrist"),
    }
    root_region, middle_region, end_region = triples[kind]
    by_region: dict[str, dict[str, object]] = {}
    for joint in articulation.joints:
        by_region.setdefault(joint.region, {})[joint.side] = joint

    roots = by_region.get(root_region, {})
    middles = by_region.get(middle_region, {})
    ends = by_region.get(end_region, {})
    chains = []
    for side, root in sorted(roots.items()):
        middle, end = middles.get(side), ends.get(side)
        if middle is None or end is None:
            continue
        upper = _distance(root.pivot, middle.pivot)
        lower = _distance(middle.pivot, end.pivot)
        if upper <= 1e-6 or lower <= 1e-6:
            continue
        chains.append(IKChainSpecification(
            chain_id=f"{kind}_{side}", root_region=root_region,
            middle_region=middle_region, end_region=end_region, side=side,
            upper_length=upper, lower_length=lower,
            # Hinges declare a single free axis; use it so the solve stays
            # inside the limits the articulation map already published.
            axis=_hinge_axis(middle), bend_sign=1.0,
        ))
    return tuple(chains)


def _hinge_axis(joint) -> int:
    limits = joint.rotation_limits_degrees
    free = [index for index, limit in enumerate(limits) if limit > 0]
    return free[0] if len(free) == 1 else 1


def _distance(a, b) -> float:
    return hypot(hypot(a[0] - b[0], a[1] - b[1]), a[2] - b[2])


def summarise(results) -> IKValidationReport:
    solves = list(results)
    residuals = [result.residual for result in solves] or [0.0]
    notes = tuple(dict.fromkeys(
        result.note for result in solves if result.note
    ))
    return IKValidationReport(
        chains=len({result.chain_id for result in solves}),
        solves=len(solves),
        reach_clamps=sum(1 for result in solves if result.clamped_reach),
        limit_clamps=sum(1 for result in solves if result.clamped_limit),
        max_residual=round(max(residuals), 6),
        mean_residual=round(sum(residuals) / len(residuals), 6),
        notes=notes,
    )
