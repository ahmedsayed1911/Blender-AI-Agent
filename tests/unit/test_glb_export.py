import json
from pathlib import Path
import struct

import pytest

from core.export_models import ModelBounds, validate_glb
from core.tools.visual import ExportGLBTool


class Adapter:
    def export_glb(self, **kwargs): self.kwargs = kwargs; return kwargs


def _glb(path):
    document = json.dumps({
        "asset": {"version": "2.0"}, "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": []}], "materials": [{}],
        "scenes": [{"nodes": [0]}], "scene": 0,
    }, separators=(",", ":")).encode()
    document += b" " * ((4-len(document)%4)%4)
    total = 12+8+len(document)
    path.write_bytes(
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<II", len(document), 0x4E4F534A) + document
    )


def test_export_request_safety_and_metadata():
    adapter = Adapter(); tool = ExportGLBTool(adapter)
    result = tool.execute(
        output_name="model", plan_id="safe-plan",
        object_names=["SafePlan_Mesh"], include_materials=True,
        include_cameras=False, include_lights=False, apply_transforms=True,
    )
    assert result["output_name"] == "model"
    assert tool.metadata.requires_confirmation
    assert not tool.metadata.mutates_scene
    for unsafe in ("../model", r"C:\model", r"\\server\model", "model.glb"):
        with pytest.raises(ValueError):
            tool.execute(
                output_name=unsafe, plan_id="safe-plan",
                object_names=["SafePlan_Mesh"], include_materials=True,
                include_cameras=False, include_lights=False,
                apply_transforms=True,
            )
    with pytest.raises(ValueError):
        tool.execute(
            output_name="model", plan_id="safe-plan",
            object_names=["SafePlan_Mesh"], include_materials=True,
            include_cameras=True, include_lights=False,
            apply_transforms=True,
        )


def test_glb_header_length_and_metadata():
    path = Path("artifacts/test-model.glb")
    try:
        _glb(path)
        bounds = ModelBounds((0,0,0),(1,2,3),(1,2,3))
        result = validate_glb(path, bounds)
        assert result.valid
        assert result.metadata.node_count == 1
        assert result.metadata.mesh_count == 1
        assert result.metadata.material_count == 1
        data = bytearray(path.read_bytes())
        struct.pack_into("<I", data, 8, len(data)+1)
        path.write_bytes(data)
        assert not validate_glb(path, bounds).valid
    finally:
        path.unlink(missing_ok=True)
