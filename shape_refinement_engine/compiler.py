"""Compile refinement specifications into controlled geometry operations.

Every emitted operation targets an existing allowlisted MCP tool and carries
full revision ownership. No code, operators, modifiers, or booleans.
"""

from __future__ import annotations

from geometry_engine.models import GeometryOperation, GeometryPlan, RefinementLevel

from .budget import MAX_GEOMETRY_OPERATIONS
from .models import (
    DetailFeature, MembraneFeature, RefinementSpecification, ShapeFeature,
    TransitionFeature,
)
from .validation import validate_refinement_complexity

Vector3 = tuple[float, float, float]

# Refined forms sweep through the loft tool; small details reuse the existing
# profiled-segment tool rather than introducing another operator.
LOFT_TOOL = "create_lofted_form"
SEGMENT_TOOL = "create_profiled_segment"
MEMBRANE_TOOL = "create_membrane_panel"


def _points_along(axis: Vector3, length: float, origin: Vector3, count: int):
    return [
        [
            origin[i] + axis[i] * (length * station / max(1, count - 1))
            for i in range(3)
        ]
        for station in range(count)
    ]


def _object_name(prefix: str, feature_id: str, token: str | None) -> str:
    stem = "".join(part.title() for part in feature_id.split("_"))
    base = f"{prefix}_{stem}"
    if token:
        budget = 63 - (len(token) + 1)
        return f"{base[:budget]}_{token}"
    return base[:63]


def _form_operation(
    form: ShapeFeature, *, ownership: dict, name: str,
) -> GeometryOperation:
    count = len(form.sections)
    path = _points_along(form.axis, form.length, form.origin, count)
    sections = [
        {
            "width": round(float(section.width), 6),
            "height": round(float(section.height), 6),
            "profile": section.profile.value,
            "roll_degrees": round(float(section.roll_degrees), 4),
            "corner_radius": round(float(section.corner_radius), 4),
        }
        for section in form.sections
    ]
    return GeometryOperation(
        operation_id="",
        tool_name=LOFT_TOOL,
        component_id=form.component_id,
        semantic_role=form.semantic_role,
        arguments={
            **ownership,
            "component_id": form.component_id,
            "semantic_role": form.semantic_role,
            "name": name,
            "path": path,
            "sections": sections,
            "sides": int(form.sides),
            "capped": True,
            "smooth": bool(form.smooth),
            "material_role": form.material_role,
        },
    )


def _detail_operation(
    detail: DetailFeature, *, ownership: dict, name: str, sides: int,
) -> GeometryOperation:
    half = detail.dimensions[2] / 2
    start = [
        detail.location[0], detail.location[1], detail.location[2] - half,
    ]
    end = [
        detail.location[0], detail.location[1], detail.location[2] + half,
    ]
    return GeometryOperation(
        operation_id="",
        tool_name=SEGMENT_TOOL,
        component_id=detail.component_id,
        semantic_role=detail.semantic_role,
        arguments={
            **ownership,
            "component_id": detail.component_id,
            "semantic_role": detail.semantic_role,
            "name": name,
            "start": start, "end": end,
            "start_dimensions": [
                round(float(detail.dimensions[0]), 6),
                round(float(detail.dimensions[1]), 6),
            ],
            "end_dimensions": [
                round(float(detail.dimensions[0]) * .92, 6),
                round(float(detail.dimensions[1]) * .92, 6),
            ],
            "profile": "rounded_rectangular",
            "sides": sides, "curvature": [0.0, 0.0, 0.0],
            "twist_degrees": 0.0, "capped": True, "smooth": False,
            "material_role": detail.material_role,
        },
    )


def _transition_operation(
    transition: TransitionFeature, *, ownership: dict, name: str, sides: int,
) -> GeometryOperation:
    half = transition.dimensions[2] / 2
    start = [
        transition.location[0], transition.location[1],
        transition.location[2] - half,
    ]
    end = [
        transition.location[0], transition.location[1],
        transition.location[2] + half,
    ]
    return GeometryOperation(
        operation_id="",
        tool_name=SEGMENT_TOOL,
        component_id=transition.child_component_id,
        semantic_role=f"transition_{transition.kind.value}",
        arguments={
            **ownership,
            "component_id": transition.child_component_id,
            "semantic_role": "transition",
            "name": name,
            "start": start, "end": end,
            "start_dimensions": [
                round(float(transition.dimensions[0]), 6),
                round(float(transition.dimensions[1]), 6),
            ],
            "end_dimensions": [
                round(float(transition.dimensions[0]) * .88, 6),
                round(float(transition.dimensions[1]) * .88, 6),
            ],
            "profile": transition.profile.value,
            "sides": sides, "curvature": [0.0, 0.0, 0.0],
            "twist_degrees": 0.0, "capped": True, "smooth": True,
            "material_role": transition.material_role,
        },
    )


def _membrane_operation(
    membrane: MembraneFeature, *, ownership: dict, name: str,
) -> GeometryOperation:
    return GeometryOperation(
        operation_id="",
        tool_name=MEMBRANE_TOOL,
        component_id=membrane.component_ids[0],
        semantic_role=membrane.semantic_role,
        arguments={
            **ownership,
            "component_id": membrane.component_ids[0],
            "semantic_role": membrane.semantic_role,
            "name": name,
            "outline": [
                [round(float(value), 6) for value in point]
                for point in membrane.outline
            ],
            "thickness": round(float(membrane.thickness), 6),
            "smooth": False,
            "material_role": membrane.material_role,
        },
    )


def compile_refinement_plan(
    specification: RefinementSpecification, *, plan_id: str, job_id: str,
    revision_id: str, name_prefix: str, revision_token: str | None = None,
    max_operations: int = MAX_GEOMETRY_OPERATIONS,
) -> tuple[GeometryPlan, dict[str, str], tuple[str, ...]]:
    """Compile refined forms into an owned geometry plan.

    Returns the plan, a mapping of object name -> material role, and the
    primary-form object names. Framing uses the primary names: they define the
    silhouette and stay within the camera tool's name limit on dense objects.
    """
    ownership = {
        "plan_id": plan_id, "job_id": job_id, "revision_id": revision_id,
    }
    operations: list[GeometryOperation] = []
    materials: dict[str, str] = {}
    primary_names: list[str] = []
    estimated_vertices = estimated_faces = 0
    used_names: set[str] = set()

    def unique(candidate: str) -> str:
        name = candidate
        suffix = 2
        while name in used_names:
            trimmed = candidate[: 63 - len(str(suffix)) - 1]
            name = f"{trimmed}{suffix}"
            suffix += 1
        used_names.add(name)
        return name

    def add(operation: GeometryOperation, vertices: int):
        nonlocal estimated_vertices, estimated_faces
        operations.append(GeometryOperation(
            f"ref_{len(operations) + 1:03d}", operation.tool_name,
            operation.component_id, operation.semantic_role,
            operation.arguments, operation.dependencies,
        ))
        estimated_vertices += vertices
        estimated_faces += int(vertices * .95)

    for component in specification.components:
        for index, form in enumerate((component.primary, *component.secondary)):
            name = unique(_object_name(name_prefix, form.feature_id, revision_token))
            add(_form_operation(form, ownership=ownership, name=name),
                len(form.sections) * form.sides)
            materials[name] = form.material_role
            if index == 0:
                primary_names.append(name)
        for detail in component.details:
            name = unique(_object_name(name_prefix, detail.feature_id, revision_token))
            add(_detail_operation(detail, ownership=ownership, name=name, sides=8),
                8 * 3)
            materials[name] = detail.material_role

    for membrane in specification.membranes:
        name = unique(_object_name(name_prefix, membrane.feature_id, revision_token))
        add(_membrane_operation(membrane, ownership=ownership, name=name),
            2 * len(membrane.outline) + 2)
        materials[name] = membrane.material_role

    for transition in specification.transitions:
        name = unique(_object_name(name_prefix, transition.feature_id, revision_token))
        add(_transition_operation(
            transition, ownership=ownership, name=name, sides=12
        ), 12 * 3)
        materials[name] = transition.material_role

    complexity = validate_refinement_complexity(
        len(operations), estimated_vertices, estimated_faces
    )
    if not complexity.valid:
        raise ValueError("; ".join(complexity.errors))
    if len(operations) > max_operations:
        raise ValueError(
            f"refined geometry operations exceed {max_operations}"
        )

    plan = GeometryPlan(
        plan_id, RefinementLevel.PRESENTATION, tuple(operations),
        estimated_vertices, estimated_faces,
    )
    return plan, materials, tuple(primary_names)
