"""
Shared type aliases for Blender AI Agent.

These aliases keep function signatures readable and consistent across
the monorepo without depending on Blender or the MCP runtime.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, MutableMapping, Sequence, Tuple, Union

# ---------------------------------------------------------------------------
# Primitive geometry / math
# ---------------------------------------------------------------------------

# Three-component vector (location, rotation Euler, scale, etc.)
Vector3 = Tuple[float, float, float]

# Optional four-component (quaternion, RGBA)
Vector4 = Tuple[float, float, float, float]

# ---------------------------------------------------------------------------
# JSON-compatible structures
# ---------------------------------------------------------------------------

JSONPrimitive = Union[str, int, float, bool, None]
JSONValue = Union[JSONPrimitive, List["JSONValue"], Dict[str, "JSONValue"]]
JSONDict = Dict[str, JSONValue]
JSONMapping = Mapping[str, JSONValue]
MutableJSONDict = MutableMapping[str, JSONValue]

# ---------------------------------------------------------------------------
# Blender-oriented string unions (as plain str for runtime flexibility)
# ---------------------------------------------------------------------------

# Common bpy object types: MESH, CURVE, EMPTY, LIGHT, CAMERA, ARMATURE, ...
ObjectType = str

# Tool name used by the local registry and future MCP surface
ToolName = str

# Arbitrary kwargs bag for tool invocation
ToolArguments = Mapping[str, Any]

# Sequence of object names
ObjectNameList = Sequence[str]
