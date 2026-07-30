"""Parametric placement engine: AnatomySpecification -> ComponentNode tuple.

Generalizes the coordinate math that used to be hand-written once per
creature template into reusable, count-driven placement functions. All
arithmetic is deterministic pure Python; no bpy.
"""

from __future__ import annotations

from generation_engine.models import ComponentNode

from .archetypes import ARCHETYPE_TEMPLATES
from .models import AnatomySpecification, NodeKind

_SIDES = (("left", 1), ("right", -1))

_COMPONENT_TYPE = {
    NodeKind.BODY_CORE: "body",
    NodeKind.NECK_SEGMENT: "neck",
    NodeKind.HEAD: "head",
    NodeKind.JAW: "jaw",
    NodeKind.MANDIBLE: "mandible",
    NodeKind.HORN: "horn",
    NodeKind.EYE: "eye",
    NodeKind.EAR: "ear",
    NodeKind.DORSAL_SPINE: "spine",
    NodeKind.LIMB_UPPER: "leg",
    NodeKind.LIMB_LOWER: "leg",
    NodeKind.TAIL_SEGMENT: "tail",
    NodeKind.WING_SHOULDER: "wing_shoulder",
    NodeKind.WING_ARM: "arm",
    NodeKind.WING_MEMBRANE: "wing_membrane",
}
_MATERIAL = {
    NodeKind.BODY_CORE: "skin_primary",
    NodeKind.NECK_SEGMENT: "skin_primary",
    NodeKind.HEAD: "skin_secondary",
    NodeKind.JAW: "mouth",
    NodeKind.MANDIBLE: "horn",
    NodeKind.HORN: "horn",
    NodeKind.EYE: "eyes",
    NodeKind.EAR: "skin_secondary",
    NodeKind.DORSAL_SPINE: "horn",
    NodeKind.LIMB_UPPER: "skin_secondary",
    NodeKind.LIMB_LOWER: "skin_secondary",
    NodeKind.TAIL_SEGMENT: "skin_primary",
    NodeKind.WING_SHOULDER: "skin_secondary",
    NodeKind.WING_ARM: "skin_secondary",
    NodeKind.WING_MEMBRANE: "membrane",
}
_STRATEGY = {
    NodeKind.BODY_CORE: "sphere",
    NodeKind.NECK_SEGMENT: "tapered_segment",
    NodeKind.HEAD: "sphere",
    NodeKind.JAW: "cube",
    NodeKind.MANDIBLE: "tapered_segment",
    NodeKind.HORN: "tapered_segment",
    NodeKind.EYE: "sphere",
    NodeKind.EAR: "sphere",
    NodeKind.DORSAL_SPINE: "tapered_segment",
    NodeKind.LIMB_UPPER: "tapered_segment",
    NodeKind.LIMB_LOWER: "tapered_segment",
    NodeKind.LIMB_TERMINAL: "sphere",
    NodeKind.TAIL_SEGMENT: "tapered_segment",
    NodeKind.WING_SHOULDER: "sphere",
    NodeKind.WING_ARM: "tapered_segment",
    NodeKind.WING_MEMBRANE: "tapered_segment",
}


def compile_anatomy_to_components(
    spec: AnatomySpecification,
) -> tuple[ComponentNode, ...]:
    template = ARCHETYPE_TEMPLATES[spec.archetype]
    by_id = {node.node_id: node for node in spec.graph.nodes}
    loc: dict[str, tuple[float, float, float]] = {}
    dim: dict[str, tuple[float, float, float]] = {}
    att: dict[str, tuple[float, float, float] | None] = {}
    rot: dict[str, tuple[float, float, float]] = {}

    torso_len = template.torso_length
    torso_wid = template.torso_width
    torso_hi = template.torso_height
    stance = template.stance_height

    loc["torso"] = (0.0, 0.0, stance)
    dim["torso"] = (torso_len, torso_wid, torso_hi)
    att["torso"] = None
    rot["torso"] = (0.0, 0.0, 0.0)

    if "rear_mass" in by_id:
        rd = (torso_wid, torso_wid * 1.05, torso_hi * 1.05)
        rx = -torso_len * .32
        rz = stance + torso_hi * .05
        loc["rear_mass"] = (rx, 0.0, rz)
        dim["rear_mass"] = rd
        att["rear_mass"] = (rx + rd[0] * .3, 0.0, rz)
        rot["rear_mass"] = (0.0, 0.0, 0.0)
    if "chest_mass" in by_id:
        cd = (torso_wid * .95, torso_wid * 1.05, torso_hi * 1.05)
        cx = torso_len * .3
        cz = stance + torso_hi * .06
        loc["chest_mass"] = (cx, 0.0, cz)
        dim["chest_mass"] = cd
        att["chest_mass"] = (cx - cd[0] * .28, 0.0, cz)
        rot["chest_mass"] = (0.0, 0.0, 0.0)

    forward_anchor = "chest_mass" if "chest_mass" in by_id else "torso"
    forward_point = (
        loc[forward_anchor][0] + dim[forward_anchor][0] * .35, 0.0,
        loc[forward_anchor][2],
    )

    # Neck chain.
    neck_nodes = sorted(
        (n for n in spec.graph.nodes if n.kind is NodeKind.NECK_SEGMENT),
        key=lambda n: n.chain_index,
    )
    previous_point = forward_point
    for node in neck_nodes:
        seg_len = .55
        step = (
            previous_point[0] + seg_len * .8, 0.0,
            previous_point[2] + seg_len * .55,
        )
        size = max(.22, torso_hi * .62 * (1 - node.chain_index * .07))
        loc[node.node_id] = step
        dim[node.node_id] = (size, size, seg_len * 1.2)
        att[node.node_id] = previous_point
        rot[node.node_id] = (0.0, 35.0, 0.0)
        previous_point = step

    # Head.
    head_size = max(.45, torso_hi * .8)
    head_point = (
        previous_point[0] + head_size * .55, 0.0,
        previous_point[2] + head_size * .18,
    )
    loc["head"] = head_point
    dim["head"] = (head_size * 1.05, head_size * .78, head_size * .68)
    att["head"] = previous_point
    rot["head"] = (0.0, 0.0, 0.0)
    head_dx, head_dy, head_dz = dim["head"]
    hx, _, hz = head_point

    if "jaw" in by_id:
        jd = (head_dx * .75, head_dy * .85, head_dz * .32)
        jx, jz = hx + head_dx * .18, hz - head_dz * .35
        loc["jaw"] = (jx, 0.0, jz)
        dim["jaw"] = jd
        att["jaw"] = (hx + head_dx * .05, 0.0, hz - head_dz * .15)
        rot["jaw"] = (0.0, 0.0, 0.0)

    def place_pairs(kind, size, forward_offset, outward_factor, upward, horn=False):
        for node in (n for n in spec.graph.nodes if n.kind is kind):
            y = outward_factor * node.mirror_sign
            x = hx + head_dx * forward_offset
            z = hz + head_dz * upward
            loc[node.node_id] = (x, y, z)
            dim[node.node_id] = size
            att[node.node_id] = (
                hx + head_dx * forward_offset * .65, y * .78,
                hz + head_dz * upward * .7,
            )
            rot[node.node_id] = (
                (0.0, -18.0 * (1 if node.mirror_sign >= 0 else -1), 0.0)
                if horn else (0.0, 0.0, 0.0)
            )

    place_pairs(NodeKind.MANDIBLE, (.16, .1, .3), .5, head_dy * .32, -.3)
    place_pairs(NodeKind.HORN, (.15, .15, .55), -.05, head_dy * .32, .55, horn=True)
    place_pairs(NodeKind.EAR, (.18, .08, .3), -.35, head_dy * .48, .5)
    place_pairs(NodeKind.EYE, (.14, .1, .14), .35, head_dy * .36, .12)

    def place_limb_row(prefix, count, terminal_suffix, radial, *, grounded):
        rows = max(1, count // 2)
        terminal_h = .16
        for row in range(rows):
            t = .5 if rows == 1 else row / (rows - 1)
            x = torso_len * .38 - t * torso_len * .76
            for side, sign in _SIDES:
                position = "front" if row == 0 else (
                    "back" if row == rows - 1 else f"mid{row}"
                )
                base_id = f"{prefix}_{position}_{side}"
                y_base = torso_wid * .55
                splay = (row - (rows - 1) / 2) * (10.0 if radial else 0.0)
                # Legs span from their torso anchor down to the ground so the
                # terminal always rests exactly on z=0; arms simply hang.
                attach_z = (
                    stance - torso_hi * .1 if grounded
                    else stance + torso_hi * .3
                )
                span = (
                    attach_z - terminal_h if grounded
                    else template.limb_length * .8
                )
                upper_len, lower_len = span * .55, span * .45
                attach_top = (x, sign * y_base, attach_z)
                upper_bottom_z = attach_z - upper_len
                upper_id = f"{base_id}_upper"
                loc[upper_id] = (x, sign * y_base, attach_z - upper_len * .5)
                dim[upper_id] = (torso_wid * .32, torso_wid * .32, upper_len)
                att[upper_id] = attach_top
                rot[upper_id] = (splay, 0.0, 0.0)
                lower_id = f"{base_id}_lower"
                lower_bottom_z = upper_bottom_z - lower_len
                loc[lower_id] = (x, sign * y_base, upper_bottom_z - lower_len * .5)
                dim[lower_id] = (torso_wid * .24, torso_wid * .24, lower_len)
                att[lower_id] = (x, sign * y_base, upper_bottom_z)
                rot[lower_id] = (0.0, 0.0, 0.0)
                terminal_id = f"{base_id}_{terminal_suffix}"
                loc[terminal_id] = (
                    x, sign * y_base,
                    terminal_h / 2 if grounded
                    else lower_bottom_z - terminal_h / 2,
                )
                dim[terminal_id] = (torso_wid * .5, torso_wid * .58, terminal_h)
                att[terminal_id] = (x, sign * y_base, lower_bottom_z)
                rot[terminal_id] = (0.0, 0.0, 0.0)

    if template.limb_count > 0:
        place_limb_row(
            "leg", template.limb_count, template.limb_terminal,
            template.limb_symmetry == "radial", grounded=True,
        )
    if template.arm_count > 0:
        place_limb_row("arm", template.arm_count, "hand", False, grounded=False)

    # Wings.
    if template.wings:
        wing_parent = "chest_mass" if "chest_mass" in by_id else "torso"
        pw = dim[wing_parent]
        px, _, pz = loc[wing_parent]
        # Wings must carry the silhouette, so the arm spans well beyond
        # the body rather than tucking against it.
        arm_len = torso_len * 1.5
        for side, sign in _SIDES:
            shoulder_id = f"wing_{side}_shoulder"
            shoulder_point = (px, sign * pw[1] * .5, pz + pw[2] * .3)
            loc[shoulder_id] = shoulder_point
            dim[shoulder_id] = (pw[0] * .22, pw[0] * .22, pw[0] * .22)
            att[shoulder_id] = (px, sign * pw[1] * .35, pz + pw[2] * .2)
            rot[shoulder_id] = (0.0, 0.0, 0.0)
            # Segment length comes from the attachment->location distance, so
            # dimensions here are cross-sections and must stay strut-thin.
            arm_id = f"wing_{side}_arm"
            arm_point = (
                shoulder_point[0] - arm_len * .1,
                sign * (abs(shoulder_point[1]) + arm_len * .62),
                shoulder_point[2] + arm_len * .34,
            )
            loc[arm_id] = arm_point
            arm_span = 2 * sum(
                (arm_point[i] - shoulder_point[i]) ** 2 for i in range(3)
            ) ** .5
            dim[arm_id] = (arm_len * .1, arm_len * .08, arm_span)
            att[arm_id] = shoulder_point
            rot[arm_id] = (0.0, 0.0, 0.0)
            fingers = sorted(
                (n for n in spec.graph.nodes
                 if n.kind is NodeKind.WING_MEMBRANE and n.mirror_sign == sign),
                key=lambda n: n.chain_index,
            )
            n_fingers = max(1, template.wing_fingers)
            for finger in fingers:
                k = finger.chain_index
                frac = k / (n_fingers - 1) if n_fingers > 1 else .5
                # Fan the membrane struts backward and outward from the wing
                # tip so the wing reads as a spread surface, not a slab.
                # Spread the fan outward first and backward second so the
                # membrane presents its surface instead of its edge.
                back = -.15 - frac * 1.15
                out = 1.0 - frac * .18
                down = -.05 - frac * .3
                scale = arm_len * (1.0 - k * .1)
                norm = (back**2 + out**2 + down**2) ** .5
                half = scale / (2 * norm)
                loc[finger.node_id] = (
                    arm_point[0] + back * half,
                    arm_point[1] + sign * out * half,
                    arm_point[2] + down * half,
                )
                # Wide, thin cross-section: each strut sweeps as a flat
                # ribbon so the fan overlaps into a readable wing surface.
                width = arm_len * (.42 - k * .05)
                dim[finger.node_id] = (width, arm_len * .022, scale)
                att[finger.node_id] = arm_point
                rot[finger.node_id] = (0.0, 0.0, 0.0)

    # Dorsal spines (midline, unpaired).
    spine_nodes = sorted(
        (n for n in spec.graph.nodes if n.kind is NodeKind.DORSAL_SPINE),
        key=lambda n: n.chain_index,
    )
    count = len(spine_nodes)
    for node in spine_nodes:
        t = node.chain_index / (count - 1) if count > 1 else .5
        x = torso_len * .42 - t * torso_len * .9
        size = .12 + .03 * (1 - abs(t - .5) * 2)
        loc[node.node_id] = (x, 0.0, stance + torso_hi * .48)
        dim[node.node_id] = (size, size, torso_hi * .42)
        att[node.node_id] = (x, 0.0, stance + torso_hi * .3)
        rot[node.node_id] = (0.0, 0.0, 0.0)

    # Tail chain.
    tail_nodes = sorted(
        (n for n in spec.graph.nodes if n.kind is NodeKind.TAIL_SEGMENT),
        key=lambda n: n.chain_index,
    )
    if tail_nodes:
        anchor_id = "rear_mass" if "rear_mass" in by_id else "torso"
        ax, _, az = loc[anchor_id]
        adx = dim[anchor_id][0]
        previous_point = (ax - adx * .42, 0.0, az)
        for node in tail_nodes:
            seg_len = .42
            step = (
                previous_point[0] - seg_len * .9, 0.0,
                previous_point[2] - seg_len * .05,
            )
            size = max(.08, torso_wid * .42 * (1 - node.chain_index * .13))
            loc[node.node_id] = step
            dim[node.node_id] = (size, size, seg_len * 1.15)
            att[node.node_id] = previous_point
            rot[node.node_id] = (0.0, -70.0, 0.0)
            previous_point = step

    components = []
    for node in spec.graph.nodes:
        if node.kind is NodeKind.LIMB_TERMINAL:
            component_type = node.node_id.rsplit("_", 1)[-1]
            material_role = "claws" if component_type == "claw" else "skin_secondary"
        else:
            component_type = _COMPONENT_TYPE[node.kind]
            material_role = _MATERIAL[node.kind]
        if node.node_id == "chest_mass":
            material_role = "skin_secondary"
        components.append(ComponentNode(
            node.node_id, component_type, node.parent_id, node.role,
            dim[node.node_id], loc[node.node_id],
            rot.get(node.node_id, (0.0, 0.0, 0.0)), att.get(node.node_id),
            node.symmetry_group, material_role, _STRATEGY[node.kind],
            () if node.parent_id is None else (node.parent_id,),
            tuple(node.tags),
        ))
    return tuple(components)
