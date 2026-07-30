"""Bounded deterministic repair mapping; never executes geometry."""

from .models import GeometryRepairAction


def repairs_for_issues(issues, *, maximum=8):
    allowed = {
        "disconnected_neck": "increase_attachment_overlap",
        "detached_jaw": "align_child_anchor",
        "tail_gap": "extend_path_start",
        "floating_horn": "align_child_anchor",
        "leg_above_ground": "ground_component",
        "arm_disconnected_from_joint": "extend_segment_endpoint",
        "shade_facing_wrong_direction": "align_profile_axis",
        "cable_detached": "extend_path_endpoint",
    }
    actions = []
    for component_id, issue in tuple(issues)[:maximum]:
        action = allowed.get(issue)
        if action:
            actions.append(GeometryRepairAction(
                f"repair_{len(actions)+1:03d}", component_id, issue, action
            ))
    return tuple(actions)
