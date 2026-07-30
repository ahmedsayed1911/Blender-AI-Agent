"""Expand declarative archetype templates into concrete anatomy graphs.

This module decides *what* parts a creature has and how they connect.
It never computes 3D coordinates -- that is :mod:`anatomy_engine.layout`.
"""

from __future__ import annotations

from dataclasses import replace

from .archetypes import ARCHETYPE_TEMPLATES
from .models import (
    AnatomyArchetype, AnatomyEdge, AnatomyGraph, AnatomyNode,
    AnatomySpecification, AppendageSpecification, NodeKind, SegmentChain,
    SurfaceFeature, SymmetryGroup,
)
from .validation import validate_anatomy_specification

_SIDES = (("left", 1), ("right", -1))


def build_anatomy_graph(archetype: AnatomyArchetype) -> AnatomySpecification:
    template = ARCHETYPE_TEMPLATES[archetype]
    nodes: list[AnatomyNode] = []
    edges: list[AnatomyEdge] = []
    symmetry_members: dict[str, list[str]] = {}
    chains: list[SegmentChain] = []
    appendages: list[AppendageSpecification] = []
    surface_features: list[SurfaceFeature] = []

    def add_node(node_id, kind, parent_id, role, *, symmetry_group=None,
                 mirror_sign=0, chain_index=0, group_index=0, tags=()):
        nodes.append(AnatomyNode(
            node_id, kind, parent_id, role, symmetry_group, mirror_sign,
            chain_index, group_index, tuple(tags),
        ))
        if parent_id is not None:
            edges.append(AnatomyEdge(
                f"edge_{parent_id}_{node_id}", parent_id, node_id, role,
            ))
        if symmetry_group is not None:
            symmetry_members.setdefault(symmetry_group, []).append(node_id)
        return node_id

    root_id = "torso"
    add_node(root_id, NodeKind.BODY_CORE, None, "body_mass",
             tags=("idle_torso",))
    tail_anchor = root_id
    if template.body_cores >= 2:
        add_node("rear_mass", NodeKind.BODY_CORE, root_id, "rear_mass",
                  tags=("idle_torso",))
        tail_anchor = "rear_mass"
    if template.body_cores >= 3:
        add_node("chest_mass", NodeKind.BODY_CORE, root_id, "chest_mass",
                  tags=("idle_torso",))

    # Neck chain + head + head features.
    neck_parent = "chest_mass" if template.body_cores >= 3 else root_id
    previous = neck_parent
    if template.neck_segments > 0:
        chains.append(SegmentChain("neck", "neck", template.neck_segments))
        for index in range(template.neck_segments):
            node_id = f"neck_segment_{index + 1}"
            add_node(node_id, NodeKind.NECK_SEGMENT, previous,
                      "neck_connection", chain_index=index)
            previous = node_id
    head_id = add_node("head", NodeKind.HEAD, previous, "head_identity",
                        tags=("idle_head",))
    if template.has_jaw:
        add_node("jaw", NodeKind.JAW, head_id, "jaw_motion",
                  tags=("idle_head",))

    def add_paired_feature(prefix, kind, role, count):
        if count <= 0:
            return
        for index in range(count):
            side, sign = _SIDES[index % 2]
            pair = index // 2 + 1
            add_node(
                f"{prefix}_{side}_{pair}", kind, head_id, role,
                symmetry_group=f"{prefix}_pair{pair}", mirror_sign=sign,
                group_index=pair,
            )
        surface_features.append(SurfaceFeature(
            f"{prefix}s", kind, "head_identity", count, f"{prefix}_pairs",
        ))

    add_paired_feature("mandible", NodeKind.MANDIBLE, "mandible", template.mandibles)
    add_paired_feature("horn", NodeKind.HORN, "horn_silhouette", template.horns)
    add_paired_feature("ear", NodeKind.EAR, "ear", template.ears)
    add_paired_feature("eye", NodeKind.EYE, "vision", template.eyes)

    # Legs / arms.
    def add_limb_row(prefix, count, terminal_suffix, chain_depth):
        rows = max(1, count // 2)
        for row in range(rows):
            position = (
                "front" if row == 0 else
                "back" if row == rows - 1 else f"mid{row}"
            )
            for side, sign in _SIDES:
                base_id = f"{prefix}_{position}_{side}"
                previous_segment = root_id
                for depth in range(chain_depth):
                    kind = NodeKind.LIMB_UPPER if depth == 0 else NodeKind.LIMB_LOWER
                    seg_id = f"{base_id}_{'upper' if depth == 0 else 'lower'}"
                    add_node(
                        seg_id, kind, previous_segment,
                        "locomotion" if depth == 0 else "lower_limb",
                        symmetry_group=f"{prefix}_{position}_seg{depth}",
                        mirror_sign=sign, chain_index=depth, group_index=row,
                    )
                    previous_segment = seg_id
                # Only legs contact the ground; arms hang from the torso.
                grounded = prefix == "leg"
                terminal_id = f"{base_id}_{terminal_suffix}"
                add_node(
                    terminal_id, NodeKind.LIMB_TERMINAL, previous_segment,
                    "ground_contact" if grounded else "grasp",
                    symmetry_group=f"{prefix}_{position}_{terminal_suffix}",
                    mirror_sign=sign, group_index=row,
                    tags=("grounded",) if grounded else (),
                )
                appendages.append(AppendageSpecification(
                    base_id, prefix, chain_depth, NodeKind.LIMB_TERMINAL,
                    f"{prefix}_{position}_seg0", row,
                ))

    if template.limb_count > 0:
        add_limb_row("leg", template.limb_count, template.limb_terminal,
                     template.limb_chain_depth)
    if template.arm_count > 0:
        add_limb_row("arm", template.arm_count, "hand", 2)

    # Wings.
    if template.wings:
        wing_parent = "chest_mass" if template.body_cores >= 3 else root_id
        for side, sign in _SIDES:
            shoulder_id = f"wing_{side}_shoulder"
            add_node(shoulder_id, NodeKind.WING_SHOULDER, wing_parent,
                      "wing_silhouette", symmetry_group="wing_shoulders",
                      mirror_sign=sign)
            arm_id = f"wing_{side}_arm"
            add_node(arm_id, NodeKind.WING_ARM, shoulder_id, "wing_silhouette",
                      symmetry_group="wing_arms", mirror_sign=sign)
            for finger in range(template.wing_fingers):
                add_node(
                    f"wing_{side}_membrane_{finger + 1}", NodeKind.WING_MEMBRANE,
                    arm_id, "wing_silhouette",
                    symmetry_group=f"wing_membrane_finger{finger + 1}",
                    mirror_sign=sign, chain_index=finger,
                )
            appendages.append(AppendageSpecification(
                f"wing_{side}", "wing", template.wing_fingers,
                NodeKind.WING_MEMBRANE, "wing_shoulders",
                0 if side == "left" else 1,
            ))
        if template.wing_fingers > 0:
            surface_features.append(SurfaceFeature(
                "wing_membranes", NodeKind.WING_MEMBRANE, "wing_silhouette",
                template.wing_fingers * 2, "wing_membranes",
            ))

    # Dorsal spines (midline, unpaired).
    if template.dorsal_spines > 0:
        for index in range(template.dorsal_spines):
            add_node(f"dorsal_spine_{index + 1}", NodeKind.DORSAL_SPINE,
                      root_id, "dorsal_silhouette", chain_index=index)
        surface_features.append(SurfaceFeature(
            "dorsal_spines", NodeKind.DORSAL_SPINE, "body_mass",
            template.dorsal_spines, None,
        ))

    # Tail chain.
    if template.tail_segments > 0:
        chains.append(SegmentChain(
            "tail", "tail", template.tail_segments, 1.0, .25,
        ))
        previous = tail_anchor
        for index in range(template.tail_segments):
            is_last = index == template.tail_segments - 1
            previous = add_node(
                f"tail_segment_{index + 1}", NodeKind.TAIL_SEGMENT, previous,
                "tail_silhouette", chain_index=index,
                tags=("idle_tail",) if is_last else (),
            )

    # Every archetype must expose at least one idle_tail-tagged node so the
    # creature_idle animation preset always has a non-empty tail_names group.
    # idle_torso and idle_tail are kept mutually exclusive per node: the MCP
    # create_creature_idle_animation tool rejects overlapping target groups.
    if not any("idle_tail" in node.tags for node in nodes):
        index = next(i for i, n in enumerate(nodes) if n.node_id == tail_anchor)
        remaining = tuple(
            tag for tag in nodes[index].tags if tag != "idle_torso"
        )
        nodes[index] = replace(nodes[index], tags=remaining + ("idle_tail",))

    graph = AnatomyGraph(
        tuple(nodes), tuple(edges), root_id,
        tuple(SymmetryGroup(key, tuple(value))
              for key, value in symmetry_members.items()),
    )
    spec = AnatomySpecification(
        archetype, graph, tuple(appendages), tuple(chains),
        tuple(surface_features),
    )
    result = validate_anatomy_specification(spec)
    if not result.valid:
        raise ValueError("; ".join(result.errors))
    return spec
