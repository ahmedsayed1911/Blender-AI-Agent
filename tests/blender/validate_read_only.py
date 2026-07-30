"""Background-mode integration checks for the read-only Blender milestone.

Run with:
    blender --background --factory-startup --python tests/blender/validate_read_only.py

The script deliberately uses only Blender's bundled Python and project code.
It does not save files, alter preferences, install packages, or mutate the
factory scene. Any failed assertion makes Blender exit with a non-zero code.
"""

from __future__ import annotations

import json
import importlib.util
import platform
import sys
import traceback
from pathlib import Path
from typing import Any

import bpy


REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _object_state(obj: Any) -> tuple[Any, ...]:
    """Return the read-only state used to detect accidental scene changes."""
    return (
        obj.as_pointer(),
        obj.name,
        obj.type,
        tuple(obj.location),
        tuple(obj.rotation_euler),
        tuple(obj.scale),
        obj.select_get(),
        obj.hide_get(),
        obj.hide_viewport,
        tuple(collection.name for collection in obj.users_collection),
    )


def _scene_state() -> tuple[Any, ...]:
    scene = bpy.context.scene
    return (
        scene.as_pointer(),
        scene.name,
        tuple(_object_state(obj) for obj in scene.objects),
        tuple(sorted(item.name for item in bpy.data.objects)),
        tuple(sorted(item.name for item in bpy.data.collections)),
        tuple(sorted(item.name for item in bpy.data.scenes)),
    )


def _scene_summary() -> dict[str, Any]:
    """Return the deterministic, human-readable mutation-check snapshot."""
    scene = bpy.context.scene
    return {
        "scene_name": scene.name,
        "object_count": len(scene.objects),
        "objects": [
            {"name": obj.name, "type": obj.type}
            for obj in sorted(scene.objects, key=lambda item: item.name)
        ],
    }


def _validate_payload(payload: dict[str, Any]) -> None:
    assert isinstance(payload.get("scene_name"), str)
    objects = payload.get("objects")
    assert isinstance(objects, list)
    required = {
        "name",
        "type",
        "location",
        "rotation",
        "scale",
        "selected",
        "collection",
        "visibility",
    }
    for obj in objects:
        assert isinstance(obj, dict)
        assert set(obj) == required
        for vector_name in ("location", "rotation", "scale"):
            vector = obj[vector_name]
            assert isinstance(vector, list) and len(vector) == 3
            assert all(isinstance(value, (int, float)) for value in vector)


def main() -> None:
    before = _scene_state()
    before_summary = _scene_summary()
    print("SCENE_BEFORE=" + json.dumps(before_summary, sort_keys=True))

    try:
        import blender_addon
        from blender_addon.scene import collect_scene_info, scene_info
        from core.bridge.base import BridgeResult
        from core.bridge.local import LocalBridge
        from core.di import ServiceContainer, build_container
        from core.models import SceneInfoData
        from core.tools.scene_info import SceneInfoTool

        print(f"BLENDER_EXECUTABLE={sys.executable}")
        print(f"BLENDER_VERSION={bpy.app.version_string}")
        print(f"BLENDER_PYTHON={platform.python_version()}")
        print("DEPENDENCY_CORE=stdlib+bpy")
        print(
            f"DEPENDENCY_MCP_AVAILABLE={importlib.util.find_spec('mcp') is not None}"
        )
        print(
            "DEPENDENCY_FASTMCP_AVAILABLE="
            f"{importlib.util.find_spec('fastmcp') is not None}"
        )
        print("DEPENDENCY_MCP_REQUIRED_IN_BLENDER=False")
        print("ADDON_IMPORT=PASS")

        registered = False
        registered_class_names = [cls.__name__ for cls in blender_addon._iter_classes()]
        try:
            blender_addon.register()
            registered = True
            assert all(hasattr(bpy.types, name) for name in registered_class_names)
            print("ADDON_REGISTER=PASS")

            typed_scene = collect_scene_info()
            assert type(typed_scene) is SceneInfoData
            print(
                "SCENE_INSPECTION_TYPE="
                f"{type(typed_scene).__module__}.{type(typed_scene).__name__}"
            )
            print("DEFAULT_SCENE_INSPECTION=PASS")

            service_result = scene_info()
            assert type(service_result) is SceneInfoData
            print(
                "SCENE_INFO_SERVICE_TYPE="
                f"{type(service_result).__module__}.{type(service_result).__name__}"
            )
            print("SCENE_INFO_SERVICE=PASS")

            tool = SceneInfoTool(scene_collector=collect_scene_info)
            tool_result = tool.execute()
            assert type(tool_result) is SceneInfoData
            print(
                "TOOL_RESULT_TYPE="
                f"{type(tool_result).__module__}.{type(tool_result).__name__}"
            )
            print("SCENE_INFO_TOOL=PASS")

            container = build_container(scene_collector=collect_scene_info)
            assert isinstance(container, ServiceContainer)
            assert isinstance(container.bridge, LocalBridge)
            print(
                "COMPOSITION_ROOT_TYPE="
                f"{type(container).__module__}.{type(container).__name__}"
            )
            print("COMPOSITION_ROOT=PASS")

            container_result = container.call_tool("scene_info")
            assert isinstance(container_result, BridgeResult)
            assert container_result.success and container_result.data is not None
            assert type(container_result.data) is SceneInfoData

            bridge_result = LocalBridge(registry=container.registry).execute_tool(
                "scene_info"
            )
            assert isinstance(bridge_result, BridgeResult)
            assert bridge_result.success and bridge_result.data is not None
            assert type(bridge_result.data) is SceneInfoData
            print(
                "LOCAL_BRIDGE_RESULT_TYPE="
                f"{type(bridge_result).__module__}.{type(bridge_result).__name__}"
            )
            print(
                "LOCAL_BRIDGE_DATA_TYPE="
                f"{type(bridge_result.data).__module__}.{type(bridge_result.data).__name__}"
            )
            print("LOCAL_BRIDGE=PASS")
            print("STRUCTURAL_VALIDATION=PASS")
            _validate_payload(bridge_result.data.to_dict())
            print(
                "SCENE_PAYLOAD="
                + json.dumps(bridge_result.data.to_dict(), sort_keys=True)
            )
        finally:
            if registered:
                blender_addon.unregister()
                assert all(
                    not hasattr(bpy.types, name) for name in registered_class_names
                )
                print("ADDON_UNREGISTER=PASS")

        after = _scene_state()
        after_summary = _scene_summary()
        print("SCENE_AFTER=" + json.dumps(after_summary, sort_keys=True))
        assert after == before, "Read-only validation mutated the factory scene"
        assert after_summary == before_summary
        print("SCENE_MUTATION=NONE")
        print("BLENDER_VALIDATION=PASS")
    except BaseException:
        print("BLENDER_VALIDATION=FAIL")
        traceback.print_exc()
        raise


if __name__ == "__main__":
    main()
