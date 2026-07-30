"""
UI panels for Blender AI Agent.

Keeps layout code isolated from operators and business logic.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import bpy

if TYPE_CHECKING:
    from bpy.types import Context


class AI_AGENT_PT_main(bpy.types.Panel):
    """
    Main sidebar panel for the AI Agent.

    Location: 3D Viewport → Sidebar (N-panel) → tab "AI Agent".
    """

    bl_label = "AI Agent"
    bl_idname = "AI_AGENT_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AI Agent"

    def draw(self, context: Context) -> None:  # noqa: ARG002
        """Draw the panel contents."""
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False

        # Header / short guidance for first-time users.
        col = layout.column(align=True)
        col.label(text="Scene tools", icon="SCENE_DATA")
        col.separator(factor=0.5)

        # Primary milestone-1 action.
        col.operator(
            "ai_agent.get_scene_info",
            text="Get Scene Info",
            icon="INFO",
        )

        # Subtle hint: output destination.
        col.separator(factor=1.0)
        hint = col.column(align=True)
        hint.scale_y = 0.85
        hint.label(text="Output: System Console", icon="CONSOLE")


# Export for package registration.
classes = (AI_AGENT_PT_main,)
