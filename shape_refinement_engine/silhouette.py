"""Deterministic silhouette analysis and bounded semantic repair.

Projects placed components onto three canonical views and reports geometric
observations only. No aesthetic judgement is made here, and repairs are
bounded, semantic nudges -- never free-form optimization.
"""

from __future__ import annotations

from dataclasses import replace

from generation_engine.models import ComponentNode

from .models import SilhouetteFinding, SilhouetteReport

Vector3 = tuple[float, float, float]

# Projection axes per view: (horizontal axis, vertical axis).
_VIEWS = {
    "front": (1, 2),        # look down +X: y across, z up
    "side": (0, 2),         # look down +Y: x across, z up
    "three_quarter": (0, 2),
}

# Roles whose visibility matters most for a readable silhouette.
_SILHOUETTE_ROLES = (
    "locomotion", "lower_limb", "ground_contact", "horn_silhouette",
    "dorsal_silhouette", "wing_silhouette", "tail_silhouette",
    "head_identity", "identity",
)

MAX_REPAIRS = 12
MAX_LATERAL_NUDGE = .18
MAX_HEIGHT_NUDGE = .12


def _rect(node: ComponentNode, view: str) -> tuple[float, float, float, float]:
    horizontal, vertical = _VIEWS[view]
    centre_h = node.location[horizontal]
    centre_v = node.location[vertical]
    if view == "three_quarter":
        # Blend x and y so parts hidden directly behind the body separate.
        centre_h = node.location[0] * .72 + node.location[1] * .69
    half_h = node.dimensions[horizontal] / 2
    half_v = node.dimensions[vertical] / 2
    return (centre_h - half_h, centre_h + half_h,
            centre_v - half_v, centre_v + half_v)


def _overlap(first, second) -> float:
    width = min(first[1], second[1]) - max(first[0], second[0])
    height = min(first[3], second[3]) - max(first[2], second[2])
    if width <= 0 or height <= 0:
        return 0.0
    area = width * height
    smallest = min(
        (first[1] - first[0]) * (first[3] - first[2]),
        (second[1] - second[0]) * (second[3] - second[2]),
    )
    return area / smallest if smallest > 0 else 0.0


def analyze_silhouette(
    nodes: tuple[ComponentNode, ...], *, occlusion_threshold: float = .82,
) -> SilhouetteReport:
    """Report deterministic silhouette observations across three views."""
    findings: list[SilhouetteFinding] = []
    occupancy: dict[str, float] = {}
    separation: dict[str, float] = {}

    interesting = [
        node for node in nodes
        if any(role in node.semantic_role for role in _SILHOUETTE_ROLES)
    ]

    for view in _VIEWS:
        rects = {node.component_id: _rect(node, view) for node in nodes}
        if not rects:
            continue
        lows_h = min(value[0] for value in rects.values())
        highs_h = max(value[1] for value in rects.values())
        lows_v = min(value[2] for value in rects.values())
        highs_v = max(value[3] for value in rects.values())
        bounding = max(1e-6, (highs_h - lows_h) * (highs_v - lows_v))
        covered = sum(
            (value[1] - value[0]) * (value[3] - value[2])
            for value in rects.values()
        )
        occupancy[view] = min(1.0, covered / bounding)

        # A silhouette-critical part almost entirely inside another reads as
        # merged into the mass.
        hidden = 0
        for node in interesting:
            own = rects[node.component_id]
            for other in nodes:
                if other.component_id == node.component_id:
                    continue
                if other.component_id == node.parent_id:
                    continue
                if max(other.dimensions) < max(node.dimensions):
                    continue
                if _overlap(own, rects[other.component_id]) >= occlusion_threshold:
                    hidden += 1
                    findings.append(SilhouetteFinding(
                        view=view,
                        issue="component_hidden_behind_mass",
                        component_ids=(node.component_id, other.component_id),
                        severity=round(
                            _overlap(own, rects[other.component_id]), 3
                        ),
                    ))
                    break
        separation[view] = 1.0 - (hidden / len(interesting) if interesting else 0.0)

    # Symmetry collapse: mirrored pairs occupying the same silhouette space.
    groups: dict[str, list[ComponentNode]] = {}
    for node in nodes:
        if node.symmetry_group:
            groups.setdefault(node.symmetry_group, []).append(node)
    for group_id, members in groups.items():
        if len(members) != 2:
            continue
        first, second = members
        lateral = abs(first.location[1] - second.location[1])
        if lateral < max(first.dimensions) * .12:
            findings.append(SilhouetteFinding(
                view="front", issue="symmetry_collapse",
                component_ids=(first.component_id, second.component_id),
                severity=1.0,
            ))

    return SilhouetteReport(
        views=tuple(_VIEWS), findings=tuple(findings),
        occupancy=occupancy, separation=separation,
    )


def repair_silhouette(
    nodes: tuple[ComponentNode, ...], report: SilhouetteReport, *,
    max_repairs: int = MAX_REPAIRS,
) -> tuple[tuple[ComponentNode, ...], tuple[str, ...]]:
    """Apply bounded semantic nudges for reported silhouette problems.

    Only lateral spread and height variation are adjusted, both clamped. This
    is deliberately not a general visual optimizer.
    """
    by_id = {node.component_id: node for node in nodes}
    applied: list[str] = []
    adjustments: dict[str, ComponentNode] = {}

    for finding in report.findings:
        if len(applied) >= max_repairs:
            break
        target_id = finding.component_ids[0]
        node = adjustments.get(target_id, by_id.get(target_id))
        if node is None:
            continue

        if finding.issue == "component_hidden_behind_mass":
            # Push the part outward along its mirrored side, or up if central.
            sign = 1.0 if node.location[1] >= 0 else -1.0
            nudge = min(MAX_LATERAL_NUDGE, max(node.dimensions) * .35)
            if abs(node.location[1]) < 1e-3:
                lift = min(MAX_HEIGHT_NUDGE, max(node.dimensions) * .25)
                new_location = (
                    node.location[0], node.location[1], node.location[2] + lift,
                )
            else:
                new_location = (
                    node.location[0], node.location[1] + sign * nudge,
                    node.location[2],
                )
            adjustments[target_id] = replace(node, location=new_location)
            applied.append(f"separated {target_id} ({finding.view})")

        elif finding.issue == "symmetry_collapse":
            for index, member_id in enumerate(finding.component_ids):
                member = adjustments.get(member_id, by_id.get(member_id))
                if member is None:
                    continue
                sign = 1.0 if index == 0 else -1.0
                nudge = min(MAX_LATERAL_NUDGE, max(member.dimensions) * .3)
                adjustments[member_id] = replace(
                    member,
                    location=(
                        member.location[0], member.location[1] + sign * nudge,
                        member.location[2],
                    ),
                )
            applied.append(f"spread symmetry group at {finding.component_ids[0]}")

    if not adjustments:
        return nodes, ()
    repaired = tuple(
        adjustments.get(node.component_id, node) for node in nodes
    )
    return repaired, tuple(applied)
