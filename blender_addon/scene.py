"""
Scene inspection business logic for Blender AI Agent.

This module is the single Blender-side source of truth for reading scene
state via ``bpy``. It returns **typed models** only
(:class:`~core.models.SceneInfoData`). JSON serialization happens at the
transport layer (bridge / operators / MCP).

Backward compatible:
- :func:`scene_info_dict` provides the original JSON-dict API.
- :class:`ObjectInfo` / :class:`SceneInfoData` are re-exported aliases.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from . import bootstrap as _bootstrap  # noqa: F401 — path setup

from core.models import ObjectInfo, SceneInfo, SceneInfoData
from core.serialization import dumps_json, to_json_dict
from core.types import JSONDict, Vector3

# Re-export canonical models so existing imports keep working.
__all__ = [
    "ObjectInfo",
    "SceneInfo",
    "SceneInfoData",
    "collect_scene_info",
    "format_scene_info_json",
    "object_info_from_bpy",
    "scene_info",
    "scene_info_dict",
]


def _as_vector3(values: Sequence[float]) -> Vector3:
    """Normalize any 3-length sequence to a float triple."""
    return (float(values[0]), float(values[1]), float(values[2]))


def _first_collection_name(obj: Any) -> str:
    """
    Return the name of the first collection that contains ``obj``.

    Falls back to an empty string when the object is not in any
    collection (unusual, but possible for temporary data).
    """
    users = getattr(obj, "users_collection", None)
    if not users:
        return ""
    first = users[0]
    return str(getattr(first, "name", "")) if first is not None else ""


def _is_visible(obj: Any) -> bool:
    """
    Return whether the object is considered visible in the viewport.

    Combines object-level hide flags commonly used by artists:
    - ``hide_get()`` — outliner eye / viewport hide
    - ``hide_viewport`` — disable in viewports
    """
    hide_get = getattr(obj, "hide_get", None)
    if callable(hide_get) and bool(hide_get()):
        return False
    if bool(getattr(obj, "hide_viewport", False)):
        return False
    return True


def object_info_from_bpy(obj: Any) -> ObjectInfo:
    """
    Build a canonical :class:`~core.models.ObjectInfo` from ``bpy``.

    Args:
        obj: A Blender object instance.

    Returns:
        Immutable object snapshot (typed model).
    """
    location = _as_vector3(obj.location)
    rotation = _as_vector3(obj.rotation_euler)
    scale = _as_vector3(obj.scale)

    return ObjectInfo(
        name=str(obj.name),
        type=str(obj.type),
        location=location,
        rotation=rotation,
        scale=scale,
        selected=bool(getattr(obj, "select_get", lambda: False)()),
        collection=_first_collection_name(obj),
        visibility=_is_visible(obj),
    )


def collect_scene_info(scene: Optional[Any] = None) -> SceneInfoData:
    """
    Collect a typed :class:`~core.models.SceneInfoData` snapshot.

    This is the preferred business-logic entry point. Callers that need
    JSON must serialize at the transport edge.
    """
    try:
        import bpy
    except ImportError as exc:  # pragma: no cover - only outside Blender
        raise RuntimeError(
            "collect_scene_info() requires Blender's bpy module. "
            "Run this code inside Blender."
        ) from exc

    resolved_scene = scene if scene is not None else bpy.context.scene
    if resolved_scene is None:
        raise RuntimeError("No active Blender scene is available.")

    objects: List[ObjectInfo] = [
        object_info_from_bpy(obj) for obj in resolved_scene.objects
    ]

    return SceneInfoData(
        scene_name=str(resolved_scene.name),
        objects=objects,
    )


def scene_info(scene: Optional[Any] = None) -> SceneInfoData:
    """
    Collect scene information as the canonical typed model.

    This public service entry point intentionally keeps serialization out of
    Blender-side business logic.
    """
    return collect_scene_info(scene=scene)


def scene_info_dict(scene: Optional[Any] = None) -> JSONDict:
    """Deprecated compatibility adapter returning a JSON-ready scene payload.

    New business code must call :func:`scene_info`, which returns
    :class:`SceneInfoData`. This wrapper delegates there and serializes only
    afterward so it cannot become the primary execution path accidentally.
    """
    return to_json_dict(scene_info(scene=scene))


def format_scene_info_json(
    data: Optional[Any] = None,
    *,
    indent: int = 2,
    ensure_ascii: bool = False,
) -> str:
    """
    Return pretty-printed JSON for scene info.

    Args:
        data: A :class:`SceneInfoData`, a dict, or ``None`` (live capture).
        indent: JSON indentation level.
        ensure_ascii: Passed through to :func:`json.dumps`.
    """
    if data is None:
        payload: Any = collect_scene_info()
    else:
        payload = data
    return dumps_json(payload, indent=indent, ensure_ascii=ensure_ascii)
