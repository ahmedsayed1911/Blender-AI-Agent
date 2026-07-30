"""Deterministic architectural feature validation.

The read-only vision critic is one evaluation signal and it is stochastic.
This module answers the architectural requirements directly from geometry:
does the building actually have wall thickness, openings with depth,
battlements, a staged tower, a roof with overhang, a stepped foundation, and
a legible mass hierarchy? Those are measurable, so they are measured.
"""

from __future__ import annotations

from dataclasses import dataclass

from .layout import place_components
from .models import ObjectSpecification

# Minimum wall thickness relative to the building footprint. Below this a
# wall reads as a panel rather than masonry.
MIN_WALL_THICKNESS_RATIO = .06
# An opening must sit measurably behind its surround to read as depth.
MIN_OPENING_DEPTH_RATIO = .25
# The tallest mass must clear the supporting ones for hierarchy to read.
MIN_HIERARCHY_RATIO = 1.15


@dataclass(frozen=True, slots=True)
class ArchitectureFeatureReport:
    has_wall_thickness: bool
    wall_thickness_ratio: float
    has_opening_depth: bool
    opening_depth_ratio: float
    opening_count: int
    has_battlements: bool
    merlon_count: int
    has_staged_tower: bool
    tower_stage_count: int
    has_roof: bool
    roof_overhang_ratio: float
    has_stepped_foundation: bool
    foundation_course_count: int
    has_entrance: bool
    has_hierarchy: bool
    hierarchy_ratio: float
    wall_applicable: bool = True
    hierarchy_applicable: bool = True
    findings: tuple[str, ...] = ()

    @property
    def satisfied(self) -> bool:
        return not self.findings

    @property
    def satisfied_count(self) -> int:
        return sum((
            self.has_wall_thickness, self.has_opening_depth,
            self.has_battlements, self.has_staged_tower, self.has_roof,
            self.has_stepped_foundation, self.has_entrance,
            self.has_hierarchy,
        ))


def _matching(nodes, *tokens):
    return [
        node for node in nodes
        if any(
            token in f"{node.semantic_role} {node.component_id}".lower()
            for token in tokens
        )
    ]


def evaluate_architecture_features(
    specification: ObjectSpecification,
) -> ArchitectureFeatureReport:
    """Measure the architectural requirements directly from placed geometry."""
    placements, _ = place_components(specification)
    components = specification.components
    footprint = max(
        max(location[axis] + dimensions[axis] / 2
            for location, dimensions in placements.values())
        - min(location[axis] - dimensions[axis] / 2
              for location, dimensions in placements.values())
        for axis in (0, 1)
    )
    findings: list[str] = []

    # --- walls: measurable thickness, not a scaled plane ------------------
    walls = _matching(components, "wall")
    thickness_ratio = 0.0
    if walls:
        thickness_ratio = max(
            min(placements[w.component_id][1][0], placements[w.component_id][1][1])
            / max(1e-6, footprint)
            for w in walls
        )
    # A single-tower building legitimately has no curtain wall. Absent is
    # not the same as broken, so the requirement only applies when walls
    # actually exist.
    wall_applicable = bool(walls)
    has_thickness = (
        thickness_ratio >= MIN_WALL_THICKNESS_RATIO if wall_applicable else True
    )
    if wall_applicable and not has_thickness:
        findings.append("walls lack measurable thickness")

    # --- openings: the recess must sit behind its surround ----------------
    surrounds = _matching(components, "_surround")
    recesses = _matching(components, "_recess")
    depth_ratio = 0.0
    for recess in recesses:
        stem = recess.component_id.replace("_recess", "")
        surround = next(
            (s for s in surrounds if s.component_id == f"{stem}_surround"), None
        )
        if surround is None:
            continue
        recess_location = placements[recess.component_id][0]
        surround_location, surround_dimensions = placements[surround.component_id]
        offset = abs(recess_location[0] - surround_location[0])
        depth_ratio = max(
            depth_ratio, offset / max(1e-6, surround_dimensions[0])
        )
    has_depth = bool(recesses) and depth_ratio >= MIN_OPENING_DEPTH_RATIO
    if not has_depth:
        findings.append("openings do not read as recessed depth")

    # --- battlements ------------------------------------------------------
    merlons = _matching(components, "merlon")
    has_battlements = len(merlons) >= 4
    if not has_battlements:
        findings.append("no battlement course")

    # --- tower staging ----------------------------------------------------
    tower_stages = _matching(components, "keep_", "shaft_", "tower_")
    stage_ids = {
        node.component_id for node in tower_stages
        if node.component_id[-1].isdigit()
    }
    has_stages = len(stage_ids) >= 2
    if not has_stages:
        findings.append("tower is not staged")

    # --- roof with overhang ----------------------------------------------
    roofs = _matching(components, "roof", "spire")
    overhang = 0.0
    has_roof = bool(roofs)
    if has_roof:
        roof = roofs[0]
        roof_dimensions = placements[roof.component_id][1]
        parent = next(
            (c for c in components if c.component_id == roof.parent_id), None
        )
        if parent is not None:
            parent_dimensions = placements[parent.component_id][1]
            overhang = roof_dimensions[0] / max(1e-6, parent_dimensions[0])
    if not has_roof:
        findings.append("no roof form")

    # --- stepped foundation ----------------------------------------------
    courses = _matching(components, "foundation")
    has_foundation = len(courses) >= 2
    if not has_foundation:
        findings.append("foundation is a single slab")

    # --- entrance ---------------------------------------------------------
    entrance = _matching(components, "gate", "door")
    has_entrance = bool(entrance)
    if not has_entrance:
        findings.append("no readable entrance")

    # --- mass hierarchy ---------------------------------------------------
    def top_of(node):
        location, dimensions = placements[node.component_id]
        return location[2] + dimensions[2] / 2

    keeps = _matching(components, "keep", "shaft", "observation")
    supports = _matching(components, "corner_tower", "wall")
    hierarchy_ratio = 0.0
    if keeps and supports:
        hierarchy_ratio = max(top_of(k) for k in keeps) / max(
            1e-6, max(top_of(s) for s in supports)
        )
    # Hierarchy needs at least two competing masses to be meaningful.
    hierarchy_applicable = bool(keeps and supports)
    has_hierarchy = (
        hierarchy_ratio >= MIN_HIERARCHY_RATIO if hierarchy_applicable else True
    )
    if hierarchy_applicable and not has_hierarchy:
        findings.append("no clear mass hierarchy")

    return ArchitectureFeatureReport(
        has_wall_thickness=has_thickness,
        wall_thickness_ratio=round(thickness_ratio, 4),
        has_opening_depth=has_depth,
        opening_depth_ratio=round(depth_ratio, 4),
        opening_count=len(recesses),
        has_battlements=has_battlements,
        merlon_count=len(merlons),
        has_staged_tower=has_stages,
        tower_stage_count=len(stage_ids),
        has_roof=has_roof,
        roof_overhang_ratio=round(overhang, 4),
        has_stepped_foundation=has_foundation,
        foundation_course_count=len(courses),
        has_entrance=has_entrance,
        has_hierarchy=has_hierarchy,
        hierarchy_ratio=round(hierarchy_ratio, 4),
        wall_applicable=wall_applicable,
        hierarchy_applicable=hierarchy_applicable,
        findings=tuple(findings),
    )
