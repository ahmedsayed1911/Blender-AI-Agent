"""Canonical models and strict validation for safe primitive design generation."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Optional

Vector3 = tuple[float, float, float]
ColorRGBA = tuple[float, float, float, float]
_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_ -]{0,62}$")


def finite(value: Any, name: str, *, minimum: float | None = None,
           maximum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and result < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    if maximum is not None and result > maximum:
        raise ValueError(f"{name} must be <= {maximum}")
    return result


def vector3(value: Any, name: str, *, positive: bool = False) -> Vector3:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{name} must contain exactly three numbers")
    result = tuple(finite(v, f"{name}[{i}]") for i, v in enumerate(value))
    if positive and any(v <= 0 for v in result):
        raise ValueError(f"{name} values must be strictly positive")
    return result  # type: ignore[return-value]


def color(value: Any, name: str = "color", *, alpha: bool = True):
    length = 4 if alpha else 3
    if not isinstance(value, (list, tuple)) or len(value) != length:
        raise ValueError(f"{name} must contain exactly {length} numbers")
    return tuple(
        finite(v, f"{name}[{i}]", minimum=0.0, maximum=1.0)
        for i, v in enumerate(value)
    )


def object_name(value: Any, name: str = "name") -> str:
    if not isinstance(value, str) or not _NAME.fullmatch(value):
        raise ValueError(
            f"{name} must start with a letter and contain only letters, "
            "digits, spaces, underscores, or hyphens (max 63 characters)"
        )
    return value


@dataclass(frozen=True, slots=True)
class TransformData:
    location: Vector3 = (0.0, 0.0, 0.0)
    rotation_degrees: Vector3 = (0.0, 0.0, 0.0)
    scale: Vector3 = (1.0, 1.0, 1.0)

    @classmethod
    def validated(cls, location=(0, 0, 0), rotation_degrees=(0, 0, 0),
                  scale=(1, 1, 1)) -> TransformData:
        return cls(vector3(location, "location"),
                   vector3(rotation_degrees, "rotation_degrees"),
                   vector3(scale, "scale", positive=True))


@dataclass(frozen=True, slots=True)
class ObjectMutationResult:
    name: str
    object_type: str
    transform: TransformData
    previous_transform: Optional[TransformData] = None
    old_name: Optional[str] = None
    materials: tuple[str, ...] = ()
    source_object_name: Optional[str] = None


@dataclass(frozen=True, slots=True)
class MaterialData:
    name: str
    base_color: ColorRGBA
    roughness: float
    metallic: float


@dataclass(frozen=True, slots=True)
class MaterialAssignmentResult:
    object_name: str
    previous_material: Optional[str]
    material_name: str


@dataclass(frozen=True, slots=True)
class LightData:
    name: str
    light_type: str
    transform: TransformData
    energy: float
    color: tuple[float, float, float]
    size: Optional[float] = None


@dataclass(frozen=True, slots=True)
class CameraData:
    name: str
    transform: TransformData
    active: bool
    created: bool


@dataclass(slots=True)
class DesignStep:
    step_id: str
    tool_name: str
    arguments: dict[str, Any]
    description: str
    dependencies: list[str] = field(default_factory=list)
    semantic_component_id: Optional[str] = None
    generated_object_role: Optional[str] = None
    status: str = "pending"
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None


@dataclass(slots=True)
class DesignPlan:
    plan_id: str
    title: str
    steps: list[DesignStep]


@dataclass(slots=True)
class DesignExecutionResult:
    plan_id: str
    success: bool
    steps: list[DesignStep]
    error: Optional[str] = None
    rollback_attempted: bool = False
    rollback_verified: bool = False
    validation: Optional["DesignValidationResult"] = None
    final_status: str = "SUCCESS"
    render_validation: Optional[object] = None


@dataclass(frozen=True, slots=True)
class DesignValidationResult:
    valid: bool
    expected_objects: tuple[str, ...]
    missing_objects: tuple[str, ...] = ()
    unexpected_removed_objects: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
