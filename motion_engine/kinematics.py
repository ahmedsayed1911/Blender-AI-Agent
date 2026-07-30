"""Pure-Python forward kinematics over the semantic articulation map.

The refined subjects are independent owned meshes whose vertices are already
in world space and whose object transforms are identity -- there is no Blender
parent hierarchy to rotate. So the hierarchy lives here: a joint rotation is
applied about its pivot, composed down the parent chain, and the result is
baked into each object's own location and rotation.

Rotating a mesh whose vertices are world-space about pivot ``P`` by ``R`` means
setting ``rotation = R`` and ``location = P - R·P``; composing joints simply
multiplies those 4x4 matrices. No bpy, no numpy.
"""

from __future__ import annotations

from math import atan2, asin, cos, degrees, radians, sin

Vector3 = tuple[float, float, float]
Matrix4 = tuple[
    tuple[float, float, float, float], tuple[float, float, float, float],
    tuple[float, float, float, float], tuple[float, float, float, float],
]

IDENTITY: Matrix4 = (
    (1.0, 0.0, 0.0, 0.0),
    (0.0, 1.0, 0.0, 0.0),
    (0.0, 0.0, 1.0, 0.0),
    (0.0, 0.0, 0.0, 1.0),
)


def multiply(a: Matrix4, b: Matrix4) -> Matrix4:
    return tuple(  # type: ignore[return-value]
        tuple(
            a[row][0] * b[0][column] + a[row][1] * b[1][column]
            + a[row][2] * b[2][column] + a[row][3] * b[3][column]
            for column in range(4)
        )
        for row in range(4)
    )


def euler_to_matrix(degrees_xyz: Vector3) -> Matrix4:
    """Blender's default XYZ euler convention: R = Rz · Ry · Rx."""
    x, y, z = (radians(value) for value in degrees_xyz)
    cx, sx, cy, sy, cz, sz = cos(x), sin(x), cos(y), sin(y), cos(z), sin(z)
    return (
        (cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx, 0.0),
        (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx, 0.0),
        (-sy, cy * sx, cy * cx, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )


def matrix_to_euler(matrix: Matrix4) -> Vector3:
    """Inverse of :func:`euler_to_matrix`, in degrees."""
    sy = -matrix[2][0]
    sy = -1.0 if sy < -1.0 else 1.0 if sy > 1.0 else sy
    y = asin(sy)
    if abs(sy) > .999999:
        # Gimbal-locked: fold the x rotation into z.
        x = 0.0
        z = atan2(-matrix[0][1], matrix[1][1])
    else:
        x = atan2(matrix[2][1], matrix[2][2])
        z = atan2(matrix[1][0], matrix[0][0])
    return (degrees(x), degrees(y), degrees(z))


def translation(offset: Vector3) -> Matrix4:
    return (
        (1.0, 0.0, 0.0, offset[0]),
        (0.0, 1.0, 0.0, offset[1]),
        (0.0, 0.0, 1.0, offset[2]),
        (0.0, 0.0, 0.0, 1.0),
    )


def rotation_about(pivot: Vector3, degrees_xyz: Vector3) -> Matrix4:
    """Rotate about a world-space pivot: T(P) · R · T(-P)."""
    rotation = euler_to_matrix(degrees_xyz)
    negative = tuple(-value for value in pivot)
    return multiply(
        translation(pivot), multiply(rotation, translation(negative))  # type: ignore[arg-type]
    )


def transform_point(matrix: Matrix4, point: Vector3) -> Vector3:
    return tuple(  # type: ignore[return-value]
        matrix[row][0] * point[0] + matrix[row][1] * point[1]
        + matrix[row][2] * point[2] + matrix[row][3]
        for row in range(3)
    )


def decompose(matrix: Matrix4) -> tuple[Vector3, Vector3]:
    """Split into the object location and XYZ euler degrees Blender needs."""
    location = (matrix[0][3], matrix[1][3], matrix[2][3])
    return location, matrix_to_euler(matrix)


class JointHierarchy:
    """The articulation map arranged for evaluation.

    Resolves each joint's parent to a joint that actually exists, preferring
    the same side so a left knee follows the left hip rather than the centre.
    """

    def __init__(self, articulation) -> None:
        self.joints = {joint.joint_id: joint for joint in articulation.joints}
        self._by_region: dict[str, list] = {}
        for joint in articulation.joints:
            self._by_region.setdefault(joint.region, []).append(joint)
        self.parents: dict[str, str | None] = {}
        for joint in articulation.joints:
            self.parents[joint.joint_id] = self._resolve_parent(joint)
        self.order = self._topological_order()
        # An object is driven by the deepest joint that lists it, so a foot
        # follows the ankle rather than also being dragged by the hip.
        self.depth = {
            joint_id: self._depth_of(joint_id) for joint_id in self.joints
        }
        self.object_joint: dict[str, str] = {}
        for joint in articulation.joints:
            for member in joint.member_ids:
                current = self.object_joint.get(member)
                if current is None or self.depth[joint.joint_id] > self.depth[current]:
                    self.object_joint[member] = joint.joint_id

    def _resolve_parent(self, joint) -> str | None:
        if joint.parent_region is None:
            return None
        candidates = self._by_region.get(joint.parent_region, [])
        if not candidates:
            return None
        same_side = next((c for c in candidates if c.side == joint.side), None)
        if same_side is not None:
            return same_side.joint_id
        # A quadruped's front_left knee still parents to the front_left hip;
        # failing that, any joint of the parent region will do.
        lateral = joint.side.split("_")[-1]
        partial = next(
            (c for c in candidates if c.side.split("_")[-1] == lateral), None
        )
        return (partial or candidates[0]).joint_id

    def _depth_of(self, joint_id: str) -> int:
        depth, current, guard = 0, joint_id, 0
        while self.parents.get(current) is not None and guard < 32:
            current = self.parents[current]  # type: ignore[assignment]
            depth += 1
            guard += 1
        return depth

    def _topological_order(self) -> tuple[str, ...]:
        ordered: list[str] = []
        seen: set[str] = set()

        def visit(joint_id: str, guard: int = 0) -> None:
            if joint_id in seen or guard > 32:
                return
            parent = self.parents.get(joint_id)
            if parent is not None and parent in self.joints:
                visit(parent, guard + 1)
            seen.add(joint_id)
            ordered.append(joint_id)

        for joint_id in self.joints:
            visit(joint_id)
        return tuple(ordered)

    def chain_to_root(self, joint_id: str) -> tuple[str, ...]:
        chain, current, guard = [], joint_id, 0
        while current is not None and guard < 32:
            chain.append(current)
            current = self.parents.get(current)  # type: ignore[assignment]
            guard += 1
        return tuple(reversed(chain))

    def evaluate(
        self, pose_degrees: dict[str, Vector3], root_offset: Vector3 = (0, 0, 0),
    ) -> dict[str, Matrix4]:
        """World matrix per joint for one pose."""
        world: dict[str, Matrix4] = {}
        for joint_id in self.order:
            joint = self.joints[joint_id]
            local = rotation_about(
                joint.pivot, pose_degrees.get(joint_id, (0.0, 0.0, 0.0))
            )
            parent = self.parents.get(joint_id)
            if parent is not None and parent in world:
                world[joint_id] = multiply(world[parent], local)
            else:
                # Root-level joints carry the whole-subject translation.
                world[joint_id] = multiply(translation(root_offset), local)
        return world
