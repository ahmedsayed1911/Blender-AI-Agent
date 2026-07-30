"""Rename the animation clips inside an exported GLB.

Blender's SCENE-mode export names its single animation after the scene. A
stable, semantic clip name ("walk", "wing_flap") is what the viewer and the
API present, so the name is rewritten in the container's JSON chunk. Only the
``name`` string changes -- no glTF extension is added and no other structure
is touched.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

JSON_CHUNK = 0x4E4F534A
BIN_CHUNK = 0x004E4942


def read_gltf_json(path: Path) -> dict:
    """The JSON chunk of a GLB, without loading any binary payload."""
    data = Path(path).read_bytes()
    offset = 12
    while offset < len(data) - 8:
        length, kind = struct.unpack_from("<II", data, offset)
        if kind == JSON_CHUNK:
            return json.loads(data[offset + 8:offset + 8 + length].decode("utf-8"))
        offset += 8 + length + ((4 - length % 4) % 4)
    raise ValueError("GLB contains no JSON chunk")


def rename_animations(path: Path, name: str) -> tuple[str, ...]:
    """Give every animation in the GLB a stable semantic name."""
    target = Path(path)
    data = bytearray(target.read_bytes())
    offset = 12
    while offset < len(data) - 8:
        length, kind = struct.unpack_from("<II", data, offset)
        payload_start = offset + 8
        if kind == JSON_CHUNK:
            document = json.loads(
                data[payload_start:payload_start + length].decode("utf-8")
            )
            animations = document.get("animations") or []
            if not animations:
                return ()
            # Blender emits one animation per object action. Merging them
            # into a single clip by rewriting this JSON chunk was attempted
            # and produced a container the GLB validator rejects, so the
            # per-object clips are named consistently instead and the viewer
            # plays them together.
            for index, animation in enumerate(animations):
                animation["name"] = (
                    name if len(animations) == 1 else f"{name}_{index + 1}"
                )
            encoded = json.dumps(document, separators=(",", ":")).encode("utf-8")
            encoded += b" " * ((4 - len(encoded) % 4) % 4)
            rest = data[payload_start + length + ((4 - length % 4) % 4):]
            rebuilt = bytearray(data[:offset])
            rebuilt += struct.pack("<II", len(encoded), JSON_CHUNK)
            rebuilt += encoded
            rebuilt += rest
            struct.pack_into("<I", rebuilt, 8, len(rebuilt))
            target.write_bytes(bytes(rebuilt))
            return tuple(animation["name"] for animation in animations)
        offset += 8 + length + ((4 - length % 4) % 4)
    return ()


def describe_animations(path: Path) -> dict:
    """Structural facts about a GLB's animation, for validation."""
    document = read_gltf_json(path)
    animations = document.get("animations") or []
    accessors = document.get("accessors") or []
    nodes = document.get("nodes") or []
    clips, animated_nodes, findings = [], set(), []
    for animation in animations:
        channels = animation.get("channels") or []
        samplers = animation.get("samplers") or []
        duration = 0.0
        for sampler in samplers:
            index = sampler.get("input")
            if index is None or index >= len(accessors):
                findings.append("sampler input accessor is out of range")
                continue
            accessor = accessors[index]
            maximum = accessor.get("max") or [0.0]
            duration = max(duration, float(maximum[0]))
        for channel in channels:
            node = (channel.get("target") or {}).get("node")
            if node is None or node >= len(nodes):
                findings.append("channel targets a node that does not exist")
                continue
            animated_nodes.add(node)
        if duration <= 0.0:
            findings.append(f"clip {animation.get('name')} has zero duration")
        clips.append({
            "name": animation.get("name", ""),
            "channels": len(channels), "samplers": len(samplers),
            "duration": round(duration, 4),
        })
    return {
        "animation_count": len(animations), "clips": clips,
        "animated_node_count": len(animated_nodes),
        "node_count": len(nodes), "findings": findings,
        "valid": not findings and bool(animations),
    }
