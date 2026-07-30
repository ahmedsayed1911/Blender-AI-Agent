"""Factory-startup validation for all safe Phase 1 Blender mutation tools."""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

import bpy

from blender_addon.bridge import default_bridge
from blender_addon.design_service import BlenderDesignService
from core.design_models import (
    CameraData,
    LightData,
    MaterialAssignmentResult,
    MaterialData,
    ObjectMutationResult,
)


def snapshot():
    scene = bpy.context.scene
    return {
        "scene_name": scene.name,
        "objects": sorted(
            (
                obj.name,
                obj.type,
                tuple(round(float(v), 6) for v in obj.location),
                tuple(round(float(v), 6) for v in obj.rotation_euler),
                tuple(round(float(v), 6) for v in obj.scale),
            )
            for obj in scene.objects
        ),
    }


def call(tool_name, **arguments):
    result = default_bridge.call_tool(tool_name, **arguments)
    assert result.success, f"{tool_name} failed: {result.error}"
    print(
        f"TOOL_PASS={tool_name} "
        f"TYPE={type(result.data).__module__}.{type(result.data).__name__}"
    )
    return result.data


def main():
    before = snapshot()
    print("INITIAL_SNAPSHOT=" + json.dumps(before))
    initial_names = {item[0] for item in before["objects"]}

    material_specs = {
        "FloorMaterial": ([0.22, 0.22, 0.24, 1], 0.7, 0.0),
        "SofaMaterial": ([0.12, 0.32, 0.42, 1], 0.65, 0.0),
        "WoodMaterial": ([0.32, 0.12, 0.04, 1], 0.45, 0.0),
        "WallMaterial": ([0.72, 0.70, 0.66, 1], 0.8, 0.0),
    }
    for name, (base_color, roughness, metallic) in material_specs.items():
        assert isinstance(
            call("create_material", name=name, base_color=base_color,
                 roughness=roughness, metallic=metallic),
            MaterialData,
        )

    primitives = [
        ("Floor", [0, 0, 0], [0, 0, 0], [5, 4, 0.1], "FloorMaterial"),
        ("BackWall", [0, 4, 2.5], [0, 0, 0], [5, 0.1, 2.5], "WallMaterial"),
        ("SofaBase", [0, 1.7, 0.65], [0, 0, 0], [2.2, 0.8, 0.4], "SofaMaterial"),
        ("SofaBackDraft", [0, 2.35, 1.45], [0, 0, 0], [2.2, 0.18, 0.9], "SofaMaterial"),
        ("CoffeeTableTop", [0, -0.7, 1.0], [0, 0, 0], [1.7, 0.9, 0.12], "WoodMaterial"),
        ("TableLeg1", [-1.35, -1.25, 0.5], [0, 0, 0], [0.12, 0.12, 0.5], "WoodMaterial"),
    ]
    for name, location, rotation, scale, material in primitives:
        assert isinstance(
            call("create_primitive", primitive_type="cube", name=name,
                 location=location, rotation_degrees=rotation, scale=scale),
            ObjectMutationResult,
        )
        assert isinstance(
            call("assign_material", object_name=name, material_name=material),
            MaterialAssignmentResult,
        )

    # Exercise transform and rename while arriving at the deterministic room.
    transformed = call(
        "transform_object", object_name="SofaBase",
        location=[0, 1.7, 0.65], rotation_degrees=[0, 0, 0],
        scale=[2.2, 0.8, 0.4],
    )
    assert isinstance(transformed, ObjectMutationResult)
    renamed = call(
        "rename_object", object_name="SofaBackDraft", new_name="SofaBack"
    )
    assert isinstance(renamed, ObjectMutationResult) and renamed.old_name == "SofaBackDraft"

    for name, location in (
        ("TableLeg2", [1.35, -1.25, 0.5]),
        ("TableLeg3", [-1.35, -0.15, 0.5]),
        ("TableLeg4", [1.35, -0.15, 0.5]),
    ):
        duplicated = call(
            "duplicate_object", source_object_name="TableLeg1",
            new_name=name, location=location
        )
        assert isinstance(duplicated, ObjectMutationResult)

    light = call(
        "create_light", name="WarmKeyLight", light_type="AREA",
        location=[2.5, -2.5, 4], rotation_degrees=[25, 0, 35],
        energy=800, color=[1, 0.72, 0.48], size=4,
    )
    assert isinstance(light, LightData)
    camera = call(
        "set_camera", name="SceneCamera", location=[8, -10, 7],
        rotation_degrees=[63, 0, 38], create_if_missing=True,
        make_active=True,
    )
    assert isinstance(camera, CameraData) and camera.active

    expected = {
        "Floor", "BackWall", "SofaBase", "SofaBack", "CoffeeTableTop",
        "TableLeg1", "TableLeg2", "TableLeg3", "TableLeg4",
        "WarmKeyLight", "SceneCamera",
    }
    names = {obj.name for obj in bpy.context.scene.objects}
    assert expected <= names
    assert initial_names <= names, "A pre-existing object was removed or renamed"
    assert bpy.data.objects["WarmKeyLight"].type == "LIGHT"
    assert bpy.data.objects["SceneCamera"].type == "CAMERA"
    assert bpy.context.scene.camera.name == "SceneCamera"
    for name in expected - {"WarmKeyLight", "SceneCamera"}:
        assert bpy.data.objects[name].type == "MESH"
        assert bpy.data.objects[name].data.materials
    assert tuple(round(v, 4) for v in bpy.data.objects["Floor"].scale) == (5.0, 4.0, 0.1)
    assert tuple(round(v, 4) for v in bpy.data.objects["SofaBase"].location) == (0.0, 1.7, 0.65)
    assert tuple(round(v, 4) for v in bpy.data.objects["TableLeg4"].location) == (1.35, -0.15, 0.5)
    assert set(material_specs) <= set(bpy.data.materials.keys())

    # Controlled identity-tracked compensation proves rollback without a public
    # delete tool (background Blender does not provide a valid global-undo context).
    rollback_before = snapshot()
    rollback_service = BlenderDesignService()
    rollback_state = rollback_service.capture_rollback_state()
    call(
        "create_primitive", primitive_type="cube", name="RollbackProbe",
        location=[0, 0, 0], rotation_degrees=[0, 0, 0], scale=[1, 1, 1],
    )
    assert "RollbackProbe" in bpy.data.objects
    assert rollback_service.rollback_to(rollback_state)
    rollback_after = snapshot()
    assert rollback_after == rollback_before, (
        "Blender undo did not restore the deterministic pre-step snapshot"
    )

    print("EXPECTED_OBJECTS=" + json.dumps(sorted(expected)))
    print("MATERIALS=" + json.dumps(sorted(material_specs)))
    print("TRANSFORMS_VALID=true")
    print("PREEXISTING_OBJECTS_PRESERVED=true")
    print("ROLLBACK_ATTEMPTED=true")
    print("ROLLBACK_VERIFIED=true")
    print("FILES_SAVED=false")
    print("PREFERENCES_MODIFIED=false")
    print("BLENDER_MUTATION_VALIDATION=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        print("BLENDER_MUTATION_VALIDATION=FAIL")
        sys.exit(1)
