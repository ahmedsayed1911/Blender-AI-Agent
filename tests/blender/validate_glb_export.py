"""Factory-startup validation of controlled, selection-isolated GLB export."""

from __future__ import annotations

import json
import os
from pathlib import Path
import struct
import sys
import traceback

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

import bpy

from blender_addon.design_service import BlenderDesignService
from core.export_models import GLBExportResult


def glb_document(path: Path) -> dict:
    data = path.read_bytes()
    assert data[:4] == b"glTF"
    length, kind = struct.unpack_from("<II", data, 12)
    assert kind == 0x4E4F534A
    return json.loads(data[20:20 + length].rstrip(b" \0"))


def main() -> None:
    os.environ["BAA_MODEL_EXPORT_DIR"] = "artifacts/exports/blender-tests"
    service = BlenderDesignService()
    factory_names = {obj.name for obj in bpy.context.scene.objects}
    factory_cube = bpy.data.objects["Cube"]
    factory_cube.select_set(True)
    bpy.context.view_layer.objects.active = factory_cube
    prior_selected = tuple(obj.name for obj in bpy.context.selected_objects)
    prior_active = bpy.context.view_layer.objects.active.name

    plan_id = "glb-test"
    generated = []
    for name, location in (
        ("GlbTest_Shade", (0.0, 0.0, 1.0)),
        ("GlbTest_Base", (0.0, 0.0, 0.25)),
    ):
        bpy.ops.mesh.primitive_cube_add(location=location)
        obj = bpy.context.object
        obj.name = name
        obj["baa_plan_id"] = plan_id
        generated.append(name)

    # Restore a non-export selection before invoking the guarded exporter.
    bpy.ops.object.select_all(action="DESELECT")
    factory_cube.select_set(True)
    bpy.context.view_layer.objects.active = factory_cube
    result = service.export_glb(
        output_name="controlled-test-model", plan_id=plan_id,
        object_names=generated, include_materials=True,
        include_cameras=False, include_lights=False, apply_transforms=True,
    )
    assert isinstance(result, GLBExportResult)
    output = Path(result.output_path)
    assert output.resolve().is_relative_to(
        (PROJECT / "artifacts/exports/blender-tests").resolve()
    )
    assert result.metadata.mesh_count == 2
    assert result.metadata.node_count >= 2
    assert result.metadata.animation_count == 0
    assert tuple(obj.name for obj in bpy.context.selected_objects) == prior_selected
    assert bpy.context.view_layer.objects.active.name == prior_active

    document = glb_document(output)
    node_names = {node.get("name") for node in document.get("nodes", ())}
    assert set(generated) <= node_names
    assert not factory_names & node_names
    assert not document.get("cameras")
    assert not any(
        extension.get("light") is not None
        for node in document.get("nodes", ())
        for extension in [node.get("extensions", {}).get(
            "KHR_lights_punctual", {}
        )]
    )
    print("GLB_PATH=" + str(output))
    print("EXPORTED_OBJECTS=" + json.dumps(generated))
    print("FACTORY_OBJECTS_EXCLUDED=true")
    print("SELECTION_RESTORED=true")
    print("METADATA=" + json.dumps({
        "nodes": result.metadata.node_count,
        "meshes": result.metadata.mesh_count,
        "materials": result.metadata.material_count,
        "animations": result.metadata.animation_count,
        "scenes": result.metadata.scene_count,
        "size": result.metadata.file_size,
        "sha256": result.metadata.sha256,
        "bounds": {
            "minimum": result.metadata.bounding_box.minimum,
            "maximum": result.metadata.bounding_box.maximum,
            "dimensions": result.metadata.bounding_box.dimensions,
        },
    }))
    output.unlink()
    print("BLENDER_GLB_EXPORT_VALIDATION=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        print("BLENDER_GLB_EXPORT_VALIDATION=FAIL")
        raise SystemExit(1)
