"""
Tool category taxonomy for Blender AI Agent.

Every tool belongs to exactly one category. Categories drive discovery,
MCP grouping, UI organization, and future permission policies.
"""

from __future__ import annotations

from enum import Enum


class ToolCategory(str, Enum):
    """
    Canonical tool categories.

    Values are stable wire/API identifiers (lowercase snake-friendly).
    """

    SCENE = "scene"
    OBJECTS = "objects"
    MESH = "mesh"
    MATERIALS = "materials"
    ANIMATION = "animation"
    LIGHTING = "lighting"
    CAMERA = "camera"
    RENDERING = "rendering"
    GEOMETRY_NODES = "geometry_nodes"
    SCULPT = "sculpt"
    UTILITIES = "utilities"

    @property
    def display_name(self) -> str:
        """Human-readable label for UI and docs."""
        labels = {
            ToolCategory.SCENE: "Scene",
            ToolCategory.OBJECTS: "Objects",
            ToolCategory.MESH: "Mesh",
            ToolCategory.MATERIALS: "Materials",
            ToolCategory.ANIMATION: "Animation",
            ToolCategory.LIGHTING: "Lighting",
            ToolCategory.CAMERA: "Camera",
            ToolCategory.RENDERING: "Rendering",
            ToolCategory.GEOMETRY_NODES: "Geometry Nodes",
            ToolCategory.SCULPT: "Sculpt",
            ToolCategory.UTILITIES: "Utilities",
        }
        return labels[self]


def all_categories() -> tuple[ToolCategory, ...]:
    """Return all categories in stable declaration order."""
    return tuple(ToolCategory)
