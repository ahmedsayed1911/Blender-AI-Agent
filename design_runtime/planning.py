"""Strict JSON parsing and policy validation for model-produced plans."""

from __future__ import annotations

import json
import re
from typing import Any

from jsonschema import Draft202012Validator

from core.design_models import DesignPlan, DesignStep

_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class PlanValidationError(ValueError):
    """A model plan failed syntax, schema, dependency, or safety policy."""


def parse_design_plan(text: str) -> DesignPlan:
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise PlanValidationError(f"Malformed DesignPlan JSON: {exc}") from exc
    if not isinstance(raw, dict) or set(raw) != {"plan_id", "title", "steps"}:
        raise PlanValidationError(
            "DesignPlan must contain only plan_id, title, and steps"
        )
    if not isinstance(raw["plan_id"], str) or not _ID.fullmatch(raw["plan_id"]):
        raise PlanValidationError("plan_id is invalid")
    if not isinstance(raw["title"], str) or not raw["title"].strip():
        raise PlanValidationError("title must be a non-empty string")
    if not isinstance(raw["steps"], list):
        raise PlanValidationError("steps must be an array")
    steps: list[DesignStep] = []
    required = {"step_id", "tool_name", "arguments", "description", "dependencies"}
    for index, item in enumerate(raw["steps"]):
        if not isinstance(item, dict) or set(item) != required:
            raise PlanValidationError(
                f"Step {index} must contain only {sorted(required)}"
            )
        if not isinstance(item["step_id"], str) or not _ID.fullmatch(item["step_id"]):
            raise PlanValidationError(f"Step {index} has an invalid step_id")
        if not isinstance(item["tool_name"], str) or not item["tool_name"]:
            raise PlanValidationError(f"Step {index} has an invalid tool_name")
        if not isinstance(item["arguments"], dict):
            raise PlanValidationError(f"Step {index} arguments must be an object")
        if not isinstance(item["description"], str) or not item["description"].strip():
            raise PlanValidationError(f"Step {index} description is required")
        if not isinstance(item["dependencies"], list) or not all(
            isinstance(dep, str) and _ID.fullmatch(dep)
            for dep in item["dependencies"]
        ):
            raise PlanValidationError(f"Step {index} dependencies are invalid")
        steps.append(DesignStep(**item))
    return DesignPlan(raw["plan_id"], raw["title"], steps)


def validate_design_plan(
    plan: DesignPlan,
    tools: list[dict[str, Any]],
    *,
    max_steps: int,
) -> DesignPlan:
    if not plan.steps:
        raise PlanValidationError("DesignPlan must contain at least one step")
    if len(plan.steps) > max_steps:
        raise PlanValidationError(
            f"Plan has {len(plan.steps)} steps; maximum is {max_steps}"
        )
    catalog = {tool["name"]: tool for tool in tools}
    ids = [step.step_id for step in plan.steps]
    if len(ids) != len(set(ids)):
        raise PlanValidationError("Duplicate step_id values are not allowed")
    id_set = set(ids)
    for step in plan.steps:
        if step.tool_name not in catalog:
            raise PlanValidationError(f"Unknown or unavailable tool: {step.tool_name}")
        tool = catalog[step.tool_name]
        metadata = tool.get("metadata") or {}
        if metadata.get("permission_level") != "write":
            raise PlanValidationError(
                f"Design step {step.step_id} must use a write tool"
            )
        if not metadata.get("mutates_scene"):
            raise PlanValidationError(
                f"Design step {step.step_id} does not use a mutation tool"
            )
        if not metadata.get("requires_confirmation"):
            raise PlanValidationError(
                f"Mutation tool {step.tool_name} lacks confirmation policy"
            )
        schema = tool.get("inputSchema") or {}
        errors = sorted(
            Draft202012Validator(schema).iter_errors(step.arguments),
            key=lambda error: list(error.path),
        )
        if errors:
            raise PlanValidationError(
                f"Invalid arguments for {step.step_id}/{step.tool_name}: "
                f"{errors[0].message}"
            )
        for dependency in step.dependencies:
            if dependency not in id_set:
                raise PlanValidationError(
                    f"Step {step.step_id} has unknown dependency {dependency}"
                )
            if dependency == step.step_id:
                raise PlanValidationError(
                    f"Step {step.step_id} cannot depend on itself"
                )
    _assert_acyclic(plan.steps)
    return plan


def _assert_acyclic(steps: list[DesignStep]) -> None:
    dependencies = {step.step_id: set(step.dependencies) for step in steps}
    remaining = set(dependencies)
    while remaining:
        ready = {
            step_id for step_id in remaining
            if not (dependencies[step_id] & remaining)
        }
        if not ready:
            raise PlanValidationError("DesignPlan contains a dependency cycle")
        remaining -= ready


def concise_plan(plan: DesignPlan) -> str:
    lines = [f"Proposed design plan ({plan.plan_id}):", ""]
    groups = (
        ("Scene mutations", {
            "create_primitive", "transform_object", "duplicate_object",
            "rename_object", "create_material", "assign_material",
            "create_light", "set_camera", "add_bevel_modifier",
            "set_smooth_shading", "create_collection",
            "move_to_collection", "aim_camera_at",
            "create_tapered_segment", "add_controlled_subdivision",
        }),
        ("Render configuration", {"configure_render"}),
        ("File output", {"render_preview"}),
    )
    numbered = {id(step): index for index, step in enumerate(plan.steps, 1)}
    for title, names in groups:
        selected = [step for step in plan.steps if step.tool_name in names]
        if not selected:
            continue
        lines.append(f"{title}:")
        for step in selected:
            lines.append(
                f"{numbered[id(step)]}. {step.description} using {step.tool_name}"
            )
        lines.append("")
    return "\n".join(lines)


def is_affirmative_confirmation(response: str) -> bool:
    """Only explicit y/yes (case-insensitive, surrounding space ignored)."""
    return response.strip().lower() in {"y", "yes"}
