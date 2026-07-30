"""
Blender operators for Blender AI Agent.

Operators are thin adapters: they own Blender report/UI feedback and
delegate all real work to the bridge / tool layer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Set

import bpy

from .bridge import default_bridge, format_exception_for_log
from .scene import format_scene_info_json

if TYPE_CHECKING:
    from bpy.types import Context


class AI_AGENT_OT_get_scene_info(bpy.types.Operator):
    """
    Collect scene information and print formatted JSON to the console.

    Invoked from the AI Agent sidebar button "Get Scene Info".
    """

    bl_idname = "ai_agent.get_scene_info"
    bl_label = "Get Scene Info"
    bl_description = (
        "Collect the active scene name and per-object properties, "
        "then print formatted JSON to the system console"
    )
    bl_options = {"REGISTER"}

    def execute(self, context: "Context") -> Set[str]:  # noqa: ARG002
        """
        Run ``scene_info`` via the local bridge and print JSON.

        Returns:
            ``{'FINISHED'}`` on success, ``{'CANCELLED'}`` on failure.
        """
        try:
            result = default_bridge.get_scene_info()
        except Exception as exc:  # noqa: BLE001 — show unexpected failures
            tb = format_exception_for_log(exc)
            print(tb)
            self.report({"ERROR"}, f"Get Scene Info failed: {exc}")
            return {"CANCELLED"}

        if not result.success or result.data is None:
            error_text = result.error or "Unknown error"
            print(result.to_json())
            self.report({"ERROR"}, f"Get Scene Info failed: {error_text}")
            return {"CANCELLED"}

        # Transport edge: print formatted JSON of the scene payload.
        formatted = format_scene_info_json(result.data)
        print("=" * 72)
        print("Blender AI Agent — Scene Info")
        print("=" * 72)
        print(formatted)
        print("=" * 72)

        object_count = result.data.object_count
        scene_name = result.data.scene_name
        self.report(
            {"INFO"},
            f"Scene '{scene_name}': {object_count} object(s). "
            "JSON printed to system console.",
        )
        return {"FINISHED"}


# Export for package registration.
classes = (AI_AGENT_OT_get_scene_info,)
