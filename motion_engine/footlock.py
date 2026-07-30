"""Contact-aware foot locking.

Milestone 16B held planted feet still by moving the *root* to cancel their
drift. That works only while every planted limb agrees on how fast the body is
travelling; a quadruped's front and rear pairs do not, so one pair slid.

Here the limbs absorb the disagreement instead. The clip is baked once to see
where each foot actually goes, a lock target is chosen per contact interval,
and two-bone IK re-solves that limb's hip and knee so the foot stays on its
target while the body moves as the style intends. The root keeps its measured
curve; only the legs are corrected.

Pure Python, deterministic, and bounded by the articulation map's own joint
limits.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from .ik import (
    IKChainSpecification, IKSolveResult, build_chains, invert_rigid,
    solve_two_bone, summarise,
)
from .kinematics import JointHierarchy, Vector3, transform_point
from .models import MotionClipSpecification, RootMotion, RootMotionKind
from .sampler import bake_clip, build_pose


@dataclass(frozen=True, slots=True)
class FootLockInterval:
    chain_id: str
    label: str
    start_frame: int
    end_frame: int
    target: Vector3

    @property
    def frame_count(self) -> int:
        return self.end_frame - self.start_frame + 1


@dataclass(frozen=True, slots=True)
class ContactCorrection:
    """Everything the lock pass did, for the motion report."""

    intervals: tuple[FootLockInterval, ...] = ()
    solves: int = 0
    reach_clamps: int = 0
    limit_clamps: int = 0
    max_residual: float = 0.0
    mean_residual: float = 0.0
    corrected_frames: int = 0
    # How much further the limbs would have to reach to hit every target.
    shortfall: float = 0.0
    settle: float = 0.0
    notes: tuple[str, ...] = field(default_factory=tuple)
    applied: bool = False
    reason: str = ""

    def summary(self) -> dict:
        return {
            "applied": self.applied, "reason": self.reason,
            "intervals": len(self.intervals), "solves": self.solves,
            "reach_clamps": self.reach_clamps,
            "limit_clamps": self.limit_clamps,
            "max_residual": self.max_residual,
            "mean_residual": self.mean_residual,
            "corrected_frames": self.corrected_frames,
            "reach_shortfall": self.shortfall,
            "body_settle": self.settle,
            "notes": list(self.notes),
        }


def _rest_direction(hierarchy, chain) -> Vector3:
    """Which way the limb hangs at rest, normalised."""
    root = _joint(hierarchy, chain.root_region, chain.side)
    end = _joint(hierarchy, chain.end_region, chain.side)
    if root is None or end is None:
        return (0.0, 0.0, -1.0)
    offset = tuple(end.pivot[i] - root.pivot[i] for i in range(3))
    length = sum(value * value for value in offset) ** .5 or 1.0
    return tuple(value / length for value in offset)  # type: ignore[return-value]


def _joint(hierarchy, region, side):
    for joint in hierarchy.joints.values():
        if joint.region == region and joint.side == side:
            return joint
    return None


def solve_foot_locks(
    clip: MotionClipSpecification, articulation, *, object_names,
    member_locations, component_parents=None, settle_passes: int = 2,
) -> tuple[MotionClipSpecification, dict[int, dict[str, Vector3]], ContactCorrection]:
    """Re-solve planted limbs so their feet hold position.

    Runs the solve, and if targets fall outside the limbs' reach settles the
    body down by the shortfall and solves again -- a subject standing at full
    leg extension cannot take a step without leaving its own reach. Returns
    the (possibly settled) clip, per-frame pose overrides, and a report.
    """
    if not clip.contacts:
        return clip, {}, ContactCorrection(reason="clip declares no contact")

    current = clip
    best: tuple = (current, {}, ContactCorrection(reason="not solved"))
    for _ in range(max(1, settle_passes)):
        solved, overrides, report = _solve_once(
            current, articulation, object_names=object_names,
            member_locations=member_locations,
            component_parents=component_parents,
        )
        best = (current, overrides, report)
        if report.reach_clamps == 0 or report.shortfall <= 1e-4:
            break
        # Buy the missing reach by settling the body, bounded so the subject
        # never sinks into the ground.
        drop = min(report.shortfall * 1.1, _max_settle(articulation))
        if drop <= 1e-4:
            break
        current = replace(current, root=replace(
            current.root,
            vertical_offset=round(current.root.vertical_offset - drop, 5),
        ))
    return best


def _max_settle(articulation) -> float:
    """How far the body may settle: a fraction of the shortest leg."""
    chains = build_chains(articulation, kind="leg")
    if not chains:
        return 0.0
    return min(chain.reach for chain in chains) * .18


def _solve_once(
    clip: MotionClipSpecification, articulation, *, object_names,
    member_locations, component_parents=None,
) -> tuple[MotionClipSpecification, dict[int, dict[str, Vector3]], ContactCorrection]:
    if not clip.contacts:
        return clip, {}, ContactCorrection(reason="clip declares no contact")

    chains = {chain.side: chain for chain in build_chains(articulation, kind="leg")}
    if not chains:
        return clip, {}, ContactCorrection(reason="subject has no solvable leg chain")

    hierarchy = JointHierarchy(articulation)
    baked = bake_clip(
        clip, articulation, object_names=object_names,
        member_locations=member_locations, component_parents=component_parents,
    )
    frames = list(range(clip.frame_start, clip.frame_end + 1))
    span = max(1, len(frames) - 1)

    overrides: dict[int, dict[str, Vector3]] = {}
    intervals: list[FootLockInterval] = []
    results: list[IKSolveResult] = []
    corrected = 0
    shortfall = 0.0

    for contact in clip.contacts:
        chain = chains.get(contact.side)
        series = baked.contact_series.get(contact.label)
        if chain is None or not series:
            continue
        indices = [
            index for index in range(len(series))
            if contact.start_time <= index / span <= contact.end_time
        ]
        if len(indices) < 2:
            continue
        # Lock to where the foot sits at the middle of the plant, held at the
        # contact height: a planted foot is on the ground, not floating with
        # the body. Pinning the height is also what lets the body settle buy
        # the limb extra reach -- a target that sinks with the hips keeps the
        # distance between them constant and the settle achieves nothing.
        middle = series[indices[len(indices) // 2]]
        target = (float(middle[0]), float(middle[1]),
                  float(contact.ground_height))
        intervals.append(FootLockInterval(
            chain.chain_id, contact.label,
            frames[indices[0]], frames[indices[-1]], target,
        ))

        root_joint = _joint(hierarchy, chain.root_region, chain.side)
        middle_joint = _joint(hierarchy, chain.middle_region, chain.side)
        if root_joint is None or middle_joint is None:
            continue
        rest_direction = _rest_direction(hierarchy, chain)
        root_limits = root_joint.rotation_limits_degrees[chain.axis]
        middle_limits = middle_joint.rotation_limits_degrees[chain.axis]

        for index in indices:
            frame = frames[index]
            time = index / span
            pose = build_pose(clip, hierarchy, time)
            offset = _root_offset_at(clip, time)
            world = hierarchy.evaluate(pose, offset)
            parent_id = hierarchy.parents.get(
                f"{chain.root_region}_{chain.side}"
            )
            parent_matrix = world.get(parent_id) if parent_id else None
            if parent_matrix is None:
                continue
            # Solve in the parent's rest frame, so the limb plane is well
            # defined however the body has turned. The parent's world matrix
            # maps rest space to posed space, so the hip pivot is already
            # correct there and only the world-space target needs mapping
            # back. Transforming the origin as well moves it away from the
            # target and every solve then reports "beyond reach".
            local = invert_rigid(parent_matrix)
            origin_local = tuple(float(v) for v in root_joint.pivot)
            target_local = transform_point(local, target)

            required = sum(
                (target_local[axis] - origin_local[axis]) ** 2
                for axis in range(3)
            ) ** .5
            shortfall = max(shortfall, required - chain.reach * .99)

            result = solve_two_bone(
                chain, origin=origin_local, target=target_local,
                rest_direction=rest_direction,
                limits=(root_limits, middle_limits),
                aim_limit=root_joint.rotation_limits_degrees[2],
            )
            results.append(replace(result, frame=frame))
            frame_overrides = overrides.setdefault(frame, {})
            # The hip carries both the in-plane swing and the aim that
            # brought its plane onto the target.
            hip_pose = [0.0, 0.0, 0.0]
            hip_pose[chain.axis] = result.root_degrees
            hip_pose[2] = result.aim_degrees
            frame_overrides[f"{chain.root_region}_{chain.side}"] = tuple(hip_pose)
            frame_overrides[f"{chain.middle_region}_{chain.side}"] = _axis(
                chain.axis, result.middle_degrees
            )
            corrected += 1

    if not results:
        return clip, {}, ContactCorrection(reason="no limb could be solved")

    report = summarise(results)
    return clip, overrides, ContactCorrection(
        intervals=tuple(intervals), solves=report.solves,
        reach_clamps=report.reach_clamps, limit_clamps=report.limit_clamps,
        max_residual=report.max_residual, mean_residual=report.mean_residual,
        corrected_frames=corrected, shortfall=round(max(0.0, shortfall), 5),
        settle=round(abs(clip.root.vertical_offset), 5),
        notes=report.notes, applied=True,
        reason="two-bone IK applied over measured contact intervals",
    )


def _axis(axis: int, value: float) -> Vector3:
    result = [0.0, 0.0, 0.0]
    result[axis] = value
    return tuple(result)  # type: ignore[return-value]


def _root_offset_at(clip, time: float) -> Vector3:
    from .sampler import _root_offset

    return _root_offset(clip, time)
