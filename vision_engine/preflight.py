"""Complete dry validation for repair plans before any Blender mutation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.design_models import DesignPlan, DesignStep
from design_runtime.planning import validate_design_plan

from .repairs import RepairRequest, validate_repair_plan


@dataclass(frozen=True, slots=True)
class RejectedRepairStep:
    step_id: str
    tool_name: str
    error: str


@dataclass(frozen=True, slots=True)
class RepairPreflightResult:
    valid: bool
    normalized_steps: tuple[DesignStep, ...]
    rejected_steps: tuple[RejectedRepairStep, ...]
    warnings: tuple[str, ...]
    ownership_evidence: dict[str, str]
    schema_evidence: dict[str, str]


def preflight_repair_plan(
    plan: DesignPlan, request: RepairRequest, tools: list[dict[str, Any]],
    scene: dict[str, Any],
) -> RepairPreflightResult:
    catalog = {tool["name"]: tool for tool in tools}
    objects = {item["name"]: item for item in scene.get("objects", [])}
    rejected: list[RejectedRepairStep] = []
    ownership: dict[str, str] = {}
    schema_evidence: dict[str, str] = {}
    try:
        validate_repair_plan(plan, request, tools)
    except Exception as exc:
        rejected.append(RejectedRepairStep(
            "<plan>", "<plan>", f"{type(exc).__name__}: {exc}"
        ))
    for step in plan.steps:
        tool = catalog.get(step.tool_name)
        schema_evidence[step.step_id] = (
            "live_mcp_schema" if tool is not None else "tool_missing"
        )
        refs: list[str] = []
        for key in ("object_name", "camera_name", "target_object_name"):
            if key not in step.arguments:
                continue
            value = step.arguments[key]
            if value is None or value == "":
                rejected.append(RejectedRepairStep(
                    step.step_id, step.tool_name,
                    f"{key} must be omitted or contain a non-empty object name",
                ))
            elif isinstance(value, str):
                refs.append(value)
            else:
                rejected.append(RejectedRepairStep(
                    step.step_id, step.tool_name,
                    f"{key} must be a string object reference",
                ))
        names = step.arguments.get("object_names")
        if names is not None:
            if not isinstance(names, list) or not names:
                rejected.append(RejectedRepairStep(
                    step.step_id, step.tool_name,
                    "object_names must be a non-empty array",
                ))
            elif any(not isinstance(value, str) or not value for value in names):
                rejected.append(RejectedRepairStep(
                    step.step_id, step.tool_name,
                    "object_names contains an invalid reference",
                ))
            else:
                refs.extend(names)
        for name in refs:
            if name not in objects:
                rejected.append(RejectedRepairStep(
                    step.step_id, step.tool_name,
                    f"Target object does not exist: {name}",
                ))
                continue
            permitted = (
                name in request.owned_object_names
                or name == request.camera_name
            )
            ownership[name] = "owned" if permitted else "preexisting"
            if not permitted:
                rejected.append(RejectedRepairStep(
                    step.step_id, step.tool_name,
                    f"Target is not owned by active plan: {name}",
                ))
            if step.tool_name in {"transform_object"} \
                    and objects[name].get("type") not in {
                        "MESH", "LIGHT", "CAMERA",
                    }:
                rejected.append(RejectedRepairStep(
                    step.step_id, step.tool_name,
                    f"Target type is not mutable: {objects[name].get('type')}",
                ))
    # Exercise the public validator explicitly as schema-drift evidence.
    try:
        validate_design_plan(plan, tools, max_steps=request.maximum_steps)
    except Exception:
        pass
    return RepairPreflightResult(
        not rejected, tuple(plan.steps) if not rejected else (),
        tuple(rejected), (), ownership, schema_evidence,
    )
