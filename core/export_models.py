from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct
from typing import Any


@dataclass(frozen=True, slots=True)
class GLBExportRequest:
    output_name: str
    plan_id: str
    object_names: tuple[str, ...]
    include_materials: bool = True
    include_cameras: bool = False
    include_lights: bool = False
    apply_transforms: bool = True


@dataclass(frozen=True, slots=True)
class ModelBounds:
    minimum: tuple[float, float, float]
    maximum: tuple[float, float, float]
    dimensions: tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class ModelMetadata:
    node_count: int; mesh_count: int; material_count: int
    animation_count: int; scene_count: int
    bounding_box: ModelBounds; file_size: int; sha256: str
    mime_type: str = "model/gltf-binary"
    export_version: int = 2; generator_version: str = "baa-glb-export-1"
    blender_version: str = "unknown"


@dataclass(frozen=True, slots=True)
class GLBExportResult:
    output_path: str; object_names: tuple[str, ...]
    include_materials: bool; apply_transforms: bool
    metadata: ModelMetadata


@dataclass(frozen=True, slots=True)
class ModelValidationResult:
    valid: bool; errors: tuple[str, ...]; metadata: ModelMetadata | None


def validate_glb(path: str | Path, bounds: ModelBounds) -> ModelValidationResult:
    target = Path(path)
    errors = []
    if not target.is_file() or target.stat().st_size < 20:
        return ModelValidationResult(False, ("GLB is missing or too small",), None)
    data = target.read_bytes()
    magic, version, declared = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF": errors.append("Invalid GLB magic")
    if version != 2: errors.append("Unsupported GLB version")
    if declared != len(data): errors.append("Declared GLB length mismatch")
    document: dict[str, Any] = {}
    offset = 12
    while offset + 8 <= len(data):
        length, kind = struct.unpack_from("<II", data, offset)
        chunk = data[offset+8:offset+8+length]
        if kind == 0x4E4F534A:
            try: document = json.loads(chunk.rstrip(b" \x00").decode())
            except (ValueError, UnicodeDecodeError): errors.append("Invalid GLB JSON")
            break
        offset += 8 + length
    metadata = ModelMetadata(
        len(document.get("nodes", [])), len(document.get("meshes", [])),
        len(document.get("materials", [])), len(document.get("animations", [])),
        len(document.get("scenes", [])), bounds, len(data),
        hashlib.sha256(data).hexdigest(), export_version=version,
    )
    if metadata.node_count < 1 or metadata.mesh_count < 1:
        errors.append("GLB contains no nodes or meshes")
    return ModelValidationResult(not errors, tuple(errors), metadata)
