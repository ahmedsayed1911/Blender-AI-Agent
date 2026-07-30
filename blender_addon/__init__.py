"""
Blender AI Agent — Blender add-on entry point.

Milestone 1 + architecture refactor: local sidebar panel with a
"Get Scene Info" operator. No networking and no live MCP in this release.

Install:
    Prefer installing so that both ``blender_addon`` and sibling ``core``
    are importable (see docs/installation.md). Development layout::

        Blender-AI-Agent/
          blender_addon/   ← enable this package
          core/

Import note:
    Submodules such as ``scene``, ``tools``, and ``bridge`` are pure
    enough to import outside Blender (for unit tests). ``operators`` and
    ``panel`` require ``bpy`` and are only loaded during register().
"""

from __future__ import annotations

from typing import TYPE_CHECKING, List, Type

from . import bootstrap  # noqa: F401 — ensure core on sys.path early

# bl_info is required by Blender's legacy add-on discovery.
bl_info = {
    "name": "Blender AI Agent",
    "author": "Blender AI Agent Contributors",
    "version": (0, 2, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > AI Agent",
    "description": (
        "AI assistant foundation for Blender. Tool-based architecture "
        "for future MCP + Qwen3-Coder-Next control of Blender."
    ),
    "warning": "",
    "doc_url": "",
    "tracker_url": "",
    "category": "Interface",
}

if TYPE_CHECKING:
    import bpy


# Populated on register(); cleared on unregister().
_registered_classes: List[Type] = []


def _iter_classes() -> List[Type]:
    """
    Load and return bpy classes in registration order.

    Deferred so ``import blender_addon.scene`` works outside Blender.
    """
    from . import operators, panel

    return [
        operators.AI_AGENT_OT_get_scene_info,
        panel.AI_AGENT_PT_main,
    ]


def register() -> None:
    """Register operators and UI panels with Blender."""
    import bpy

    global _registered_classes
    _registered_classes = _iter_classes()
    for cls in _registered_classes:
        bpy.utils.register_class(cls)
    from .runtime import start_runtime

    start_runtime()


def unregister() -> None:
    """Unregister operators and UI panels from Blender."""
    import bpy
    from .runtime import stop_runtime

    stop_runtime()

    global _registered_classes
    for cls in reversed(_registered_classes):
        bpy.utils.unregister_class(cls)
    _registered_classes = []


# Allow ``blender --python blender_addon/__init__.py`` style loading.
if __name__ == "__main__":
    register()
