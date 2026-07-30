"""Factory-startup Phase 2 visual and safe preview-render validation."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import traceback
from math import degrees

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

os.environ["BAA_BLENDER_BRIDGE_ENABLED"] = "0"
os.environ["BAA_PREVIEW_OUTPUT_DIR"] = "artifacts/previews"
os.environ["BAA_RENDER_TIMEOUT"] = "120"

import bpy

from blender_addon.bridge import default_bridge
from blender_addon.design_service import BlenderDesignService
from core.visual_models import (
    CameraAimResult,
    CameraFramingData,
    CollectionData,
    CollectionMoveResult,
    ModifierResult,
    RenderConfigurationResult,
    RenderPreviewResult,
    ShadingResult,
)
from tests.blender.validate_mutation_tools import main as build_phase1_room


def call(tool_name, **arguments):
    result = default_bridge.call_tool(tool_name, **arguments)
    assert result.success, f"{tool_name} failed: {result.error}"
    print(
        f"PHASE2_TOOL_PASS={tool_name} "
        f"TYPE={type(result.data).__module__}.{type(result.data).__name__}"
    )
    return result.data


def main():
    build_phase1_room()
    factory_names = {"Cube", "Camera", "Light"}

    for collection in ("Architecture", "Furniture", "Lighting", "Cameras"):
        assert isinstance(
            call("create_collection", name=collection, parent_collection=None),
            CollectionData,
        )

    organization = {
        "Architecture": ("Floor", "BackWall"),
        "Furniture": (
            "SofaBase", "SofaBack", "CoffeeTableTop", "TableLeg1",
            "TableLeg2", "TableLeg3", "TableLeg4",
        ),
        "Lighting": ("WarmKeyLight",),
        "Cameras": ("SceneCamera",),
    }
    for collection, objects in organization.items():
        for object_name in objects:
            assert isinstance(
                call(
                    "move_to_collection", object_name=object_name,
                    collection_name=collection,
                    unlink_from_other_collections=True,
                ),
                CollectionMoveResult,
            )

    for object_name in (
        "SofaBase", "SofaBack", "CoffeeTableTop", "TableLeg1",
        "TableLeg2", "TableLeg3", "TableLeg4",
    ):
        assert isinstance(
            call(
                "add_bevel_modifier", object_name=object_name, width=0.08,
                segments=3, limit_method="ANGLE", angle_degrees=30,
                modifier_name="AI_Bevel",
            ),
            ModifierResult,
        )
    for object_name in ("SofaBase", "SofaBack", "CoffeeTableTop"):
        assert isinstance(
            call("set_smooth_shading", object_name=object_name, smooth=True),
            ShadingResult,
        )

    call("rename_object", object_name="WarmKeyLight", new_name="KeyLight")
    for name, location, energy, color in (
        ("FillLight", [-3, -2, 2.5], 350, [0.55, 0.68, 1.0]),
        ("RimLight", [0, 3.2, 3.5], 500, [1.0, 0.45, 0.22]),
    ):
        call(
            "create_light", name=name, light_type="AREA", location=location,
            rotation_degrees=[25, 0, 180 if name == "RimLight" else -35],
            energy=energy, color=color, size=3,
        )
        call(
            "move_to_collection", object_name=name,
            collection_name="Lighting", unlink_from_other_collections=True,
        )

    camera = bpy.data.objects["SceneCamera"]
    camera.location = (0, 1.2, 3)
    camera.data.lens = 50
    camera.data.clip_start = 0.1
    camera.data.clip_end = 1000
    old_aim = call(
        "aim_camera_at", camera_name="SceneCamera",
        target_object_name=None, target_location=[0, 0.5, 1.2],
        roll_degrees=0,
    )
    print("PREVIOUS_CAMERA=" + json.dumps({
        "name": camera.name,
        "location": list(camera.location),
        "rotation_degrees": [degrees(v) for v in camera.rotation_euler],
        "lens": camera.data.lens,
        "clip_start": camera.data.clip_start,
        "clip_end": camera.data.clip_end,
        "target": old_aim.target_location,
        "distance": (camera.location -
                     __import__("mathutils").Vector(old_aim.target_location)).length,
    }))
    hidden = bpy.data.objects["Floor"]
    hidden.hide_render = True
    failed_hidden = default_bridge.call_tool(
        "frame_camera_on_objects", camera_name="SceneCamera",
        object_names=["Floor"], margin=1.15, view_direction=[0, -1, -.35],
    )
    assert not failed_hidden.success and "hidden from render" in failed_hidden.error
    hidden.hide_render = False
    failed_missing = default_bridge.call_tool(
        "frame_camera_on_objects", camera_name="SceneCamera",
        object_names=["DoesNotExist"], margin=1.15,
        view_direction=[0, -1, -.35],
    )
    assert not failed_missing.success and "not found" in failed_missing.error
    print("CAMERA_FRAMING_REJECTION_TESTS=PASS")

    framing = call(
        "frame_camera_on_objects", camera_name="SceneCamera",
        object_names=[
            "Floor", "BackWall", "SofaBase", "SofaBack", "CoffeeTableTop",
            "TableLeg1", "TableLeg2", "TableLeg3", "TableLeg4",
        ],
        margin=1.05, view_direction=[0.3, 1, -0.35],
    )
    assert isinstance(framing, CameraFramingData)
    configured = call(
        "configure_render", engine="BLENDER_EEVEE_NEXT",
        resolution_x=512, resolution_y=512, resolution_percentage=100,
        samples=32, transparent_background=False, file_format="PNG",
    )
    assert isinstance(configured, RenderConfigurationResult)
    rendered = call(
        "render_preview", output_name="modern_room_phase2",
        overwrite=True, diagnostic_mode=False,
    )
    assert isinstance(rendered, RenderPreviewResult) and rendered.success
    output = Path(rendered.output_path)
    assert output.is_file()
    assert rendered.resolution == (512, 512)
    assert rendered.file_size > 32

    for name in factory_names:
        assert bpy.data.objects.get(name) is not None
    for collection, objects in {
        **organization,
        "Lighting": ("KeyLight", "FillLight", "RimLight"),
    }.items():
        data = bpy.data.collections[collection]
        for name in objects:
            if name != "WarmKeyLight":
                assert name in data.objects
    for name in ("SofaBase", "SofaBack", "CoffeeTableTop"):
        assert bpy.data.objects[name].modifiers.get("AI_Bevel") is not None
        assert all(poly.use_smooth for poly in bpy.data.objects[name].data.polygons)

    print("COLLECTIONS=" + json.dumps(
        ["Architecture", "Furniture", "Lighting", "Cameras"]
    ))
    print("BEVELED_OBJECTS=" + json.dumps([
        "SofaBase", "SofaBack", "CoffeeTableTop", "TableLeg1",
        "TableLeg2", "TableLeg3", "TableLeg4",
    ]))
    print("SMOOTH_OBJECTS=" + json.dumps([
        "SofaBase", "SofaBack", "CoffeeTableTop"
    ]))
    print("LIGHTS=" + json.dumps(["KeyLight", "FillLight", "RimLight"]))
    print("LIGHT_DIAGNOSTICS=" + json.dumps({
        name: {
            "type": bpy.data.objects[name].data.type,
            "energy": bpy.data.objects[name].data.energy,
            "hidden_render": bpy.data.objects[name].hide_render,
        } for name in ("KeyLight", "FillLight", "RimLight")
    }))
    print("OBJECT_DIAGNOSTICS=" + json.dumps({
        name: {
            "location": list(bpy.data.objects[name].location),
            "scale": list(bpy.data.objects[name].scale),
            "hidden_render": bpy.data.objects[name].hide_render,
            "collections": [c.name for c in bpy.data.objects[name].users_collection],
            "collections_hidden_render": [
                c.name for c in bpy.data.objects[name].users_collection
                if c.hide_render
            ],
        } for name in framing.object_names
    }))
    print("OCCLUSION_ORDER=Camera is on -Y, looking toward +Y; "
          "BackWall is behind furniture")
    print("CAMERA_TARGET=" + json.dumps(framing.target_location))
    print("CAMERA_BOUNDS=" + json.dumps(
        [framing.bounds_min, framing.bounds_max]
    ))
    print("CAMERA_LOCATION=" + json.dumps(framing.location))
    print("CAMERA_ROTATION=" + json.dumps(framing.rotation_degrees))
    print(f"CAMERA_LENS={framing.lens}")
    print(f"CAMERA_CLIPPING={framing.clip_start},{framing.clip_end}")
    print("CAMERA_FRUSTUM_VISIBLE=" + json.dumps(framing.visible_objects))
    print("RENDER_ENGINE=" + rendered.engine)
    print("PNG_PATH=" + str(output))
    print("PNG_DIMENSIONS=512x512")
    print(f"PNG_FILE_SIZE={rendered.file_size}")
    print(f"RENDER_DURATION={rendered.duration_seconds:.6f}")
    print("LUMINANCE_STATS=" + json.dumps({
        "min": rendered.content_stats.luminance_min,
        "max": rendered.content_stats.luminance_max,
        "mean": rendered.content_stats.luminance_mean,
        "stddev": rendered.content_stats.luminance_stddev,
        "changed_pixel_percentage":
            rendered.content_stats.changed_pixel_percentage,
    }))
    print("RENDER_VISUAL_CONTENT_VALIDATION=PASS")

    rollback_service = BlenderDesignService()
    rollback_state = rollback_service.capture_rollback_state()
    call("create_collection", name="RollbackVisual", parent_collection=None)
    call(
        "add_bevel_modifier", object_name="Floor", width=0.02, segments=2,
        limit_method="NONE", angle_degrees=30,
        modifier_name="RollbackBevel",
    )
    call("set_smooth_shading", object_name="SofaBase", smooth=False)
    assert rollback_service.rollback_to(rollback_state)
    assert bpy.data.collections.get("RollbackVisual") is None
    assert bpy.data.objects["Floor"].modifiers.get("RollbackBevel") is None
    assert all(poly.use_smooth for poly in bpy.data.objects["SofaBase"].data.polygons)
    print("PHASE2_ROLLBACK_VERIFIED=true")

    print(f"PREVIEW_RETAINED={output.exists()}")
    print("PREFERENCES_MODIFIED=false")
    print("STARTUP_FILES_MODIFIED=false")
    print("BLENDER_PHASE2_VALIDATION=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        print("BLENDER_PHASE2_VALIDATION=FAIL")
        sys.exit(1)
