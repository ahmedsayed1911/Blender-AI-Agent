"""Canonical, Blender-independent semantic anatomy models.

These describe *what* anatomical parts a creature has and how they connect,
before any 3D coordinates are computed. Pure dataclasses, no bpy.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class AnatomyArchetype(str, Enum):
    QUADRUPED_BEAST = "quadruped_beast"
    DRAGON = "dragon"
    SPIDER = "spider"
    SERPENT = "serpent"
    BIPED_MONSTER = "biped_monster"


class NodeKind(str, Enum):
    BODY_CORE = "body_core"
    NECK_SEGMENT = "neck_segment"
    HEAD = "head"
    JAW = "jaw"
    MANDIBLE = "mandible"
    HORN = "horn"
    EYE = "eye"
    EAR = "ear"
    DORSAL_SPINE = "dorsal_spine"
    LIMB_UPPER = "limb_upper"
    LIMB_LOWER = "limb_lower"
    LIMB_TERMINAL = "limb_terminal"
    TAIL_SEGMENT = "tail_segment"
    WING_SHOULDER = "wing_shoulder"
    WING_ARM = "wing_arm"
    WING_MEMBRANE = "wing_membrane"


@dataclass(frozen=True, slots=True)
class AnatomyNode:
    node_id: str
    kind: NodeKind
    parent_id: str | None
    role: str
    symmetry_group: str | None = None
    mirror_sign: int = 0
    chain_index: int = 0
    group_index: int = 0
    tags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AnatomyEdge:
    edge_id: str
    parent_id: str
    child_id: str
    connection_role: str


@dataclass(frozen=True, slots=True)
class SymmetryGroup:
    group_id: str
    member_node_ids: tuple[str, ...]
    axis: str = "Y"


@dataclass(frozen=True, slots=True)
class AnatomyGraph:
    nodes: tuple[AnatomyNode, ...]
    edges: tuple[AnatomyEdge, ...]
    root_id: str
    symmetry_groups: tuple[SymmetryGroup, ...] = ()


@dataclass(frozen=True, slots=True)
class AppendageSpecification:
    appendage_id: str
    kind: str
    chain_length: int
    terminal_kind: NodeKind | None
    symmetry_group: str
    attachment_index: int


@dataclass(frozen=True, slots=True)
class SegmentChain:
    chain_id: str
    role: str
    segment_count: int
    start_radius_factor: float = 1.0
    end_radius_factor: float = 0.6


@dataclass(frozen=True, slots=True)
class SurfaceFeature:
    feature_id: str
    kind: NodeKind
    parent_role: str
    count: int
    symmetry_group: str | None = None


@dataclass(frozen=True, slots=True)
class AnatomySpecification:
    archetype: AnatomyArchetype
    graph: AnatomyGraph
    appendages: tuple[AppendageSpecification, ...] = ()
    chains: tuple[SegmentChain, ...] = ()
    surface_features: tuple[SurfaceFeature, ...] = ()


@dataclass(frozen=True, slots=True)
class AnatomyValidationResult:
    valid: bool
    errors: tuple[str, ...] = ()
