"""Sequential MCP-only design execution and post-execution verification."""

from __future__ import annotations

import asyncio
import time
from math import radians
from pathlib import Path
import struct
from typing import Any, Awaitable, Callable, Protocol

from core.design_models import (
    DesignExecutionResult,
    DesignPlan,
    DesignStep,
    DesignValidationResult,
)
from core.visual_models import RenderValidationResult


class DesignMCPClient(Protocol):
    async def call_tool(
        self, name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]: ...


Rollback = Callable[
    [DesignPlan, dict[str, Any]], Awaitable[tuple[bool, str]]
]


class DesignExecutor:
    """Executes a prevalidated, confirmed plan one MCP call at a time."""

    def __init__(
        self,
        mcp: DesignMCPClient,
        *,
        per_tool_timeout: float = 30.0,
        plan_timeout: float = 300.0,
        transform_tolerance: float = 1e-4,
        rollback: Rollback | None = None,
        cancellation_check: Callable[[], None] | None = None,
    ) -> None:
        self.mcp = mcp
        self.per_tool_timeout = per_tool_timeout
        self.plan_timeout = plan_timeout
        self.transform_tolerance = transform_tolerance
        self.rollback = rollback
        self.cancellation_check = cancellation_check

    async def execute(self, plan: DesignPlan) -> DesignExecutionResult:
        before = await self._call("scene_info", {})
        started = time.monotonic()
        completed: set[str] = set()
        failure: str | None = None
        failed_tool: str | None = None
        for step in plan.steps:
            if self.cancellation_check is not None:
                self.cancellation_check()
            if time.monotonic() - started > self.plan_timeout:
                failure = f"Complete-plan timeout after {self.plan_timeout}s"
                failed_tool = step.tool_name
                step.status, step.error = "failed", failure
                break
            if not set(step.dependencies).issubset(completed):
                failure = f"Dependencies not completed for {step.step_id}"
                failed_tool = step.tool_name
                step.status, step.error = "failed", failure
                break
            step.status = "running"
            try:
                step.result = await self._call(step.tool_name, step.arguments)
            except Exception as exc:  # noqa: BLE001
                failure = f"{type(exc).__name__}: {exc}"
                failed_tool = step.tool_name
                step.status, step.error = "failed", failure
                break
            step.status = "completed"
            completed.add(step.step_id)
        if failure is not None:
            for step in plan.steps:
                if step.status == "pending":
                    step.status = "skipped"
            render_failure = failed_tool in {"configure_render", "render_preview"}
            attempted = self.rollback is not None and not render_failure
            verified = False
            rollback_error = ""
            if attempted and self.rollback is not None:
                try:
                    verified, rollback_error = await self.rollback(plan, before)
                except Exception as exc:  # noqa: BLE001
                    rollback_error = f"rollback failed: {exc}"
            return DesignExecutionResult(
                plan.plan_id,
                False,
                plan.steps,
                error=failure + (f"; {rollback_error}" if rollback_error else ""),
                rollback_attempted=attempted,
                rollback_verified=verified,
                final_status=(
                    "RENDER_FAILED" if failed_tool == "render_preview"
                    else "RENDER_CONFIGURATION_FAILED"
                    if failed_tool == "configure_render"
                    else "SCENE_EXECUTION_FAILED"
                ),
            )
        validation = await self.verify(plan, before)
        if not validation.valid and self.rollback is not None:
            verified, rollback_error = await self.rollback(plan, before)
            return DesignExecutionResult(
                plan.plan_id,
                False,
                plan.steps,
                error="Post-execution verification failed"
                + (f"; {rollback_error}" if rollback_error else ""),
                rollback_attempted=True,
                rollback_verified=verified,
                validation=validation,
                final_status="VALIDATION_FAILED",
            )
        render_validation = self.validate_render(plan, validation)
        if render_validation is not None and not render_validation.valid:
            return DesignExecutionResult(
                plan.plan_id, False, plan.steps,
                error="Render integrity validation failed",
                validation=validation,
                final_status="VALIDATION_FAILED",
                render_validation=render_validation,
            )
        return DesignExecutionResult(
            plan.plan_id,
            validation.valid,
            plan.steps,
            error=None if validation.valid else "Post-execution verification failed",
            validation=validation,
            final_status="SUCCESS",
            render_validation=render_validation,
        )

    async def verify(
        self, plan: DesignPlan, before: dict[str, Any]
    ) -> DesignValidationResult:
        after = await self._call("scene_info", {})
        before_objects = {obj["name"]: obj for obj in before.get("objects", [])}
        after_objects = {obj["name"]: obj for obj in after.get("objects", [])}
        expected: dict[str, tuple[str, dict[str, Any]]] = {}
        reframed_cameras = {
            step.arguments["camera_name"]
            for step in plan.steps
            if step.tool_name in {"aim_camera_at", "frame_camera_on_objects"}
        }
        for step in plan.steps:
            args = step.arguments
            if step.tool_name in {"create_primitive", "create_tapered_segment"}:
                expected[args["name"]] = ("MESH", args)
            elif step.tool_name == "duplicate_object":
                expected[args["new_name"]] = ("MESH", args)
            elif step.tool_name == "create_light":
                expected[args["name"]] = ("LIGHT", args)
            elif step.tool_name == "set_camera":
                expected[args["name"]] = ("CAMERA", args)
        missing = tuple(sorted(set(expected) - set(after_objects)))
        removed = tuple(sorted(set(before_objects) - set(after_objects)))
        errors: list[str] = []
        for name, (object_type, args) in expected.items():
            obj = after_objects.get(name)
            if obj is None:
                continue
            if obj.get("type") != object_type:
                errors.append(f"{name} type is {obj.get('type')}, expected {object_type}")
            for source, actual_key, angular in (
                ("location", "location", False),
                ("rotation_degrees", "rotation", True),
                ("scale", "scale", False),
            ):
                if source not in args:
                    continue
                if name in reframed_cameras and source in {
                    "location", "rotation_degrees"
                }:
                    continue
                planned = args[source]
                if angular:
                    planned = [radians(value) for value in planned]
                actual = obj.get(actual_key, [])
                if len(actual) != 3 or any(
                    abs(float(a) - float(b)) > self.transform_tolerance
                    for a, b in zip(actual, planned)
                ):
                    errors.append(f"{name} {source} does not match the plan")
        return DesignValidationResult(
            valid=not missing and not removed and not errors,
            expected_objects=tuple(sorted(expected)),
            missing_objects=missing,
            unexpected_removed_objects=removed,
            errors=tuple(errors),
        )

    @staticmethod
    def validate_render(
        plan: DesignPlan, scene_validation: DesignValidationResult
    ) -> RenderValidationResult | None:
        render_step = next(
            (step for step in plan.steps if step.tool_name == "render_preview"),
            None,
        )
        if render_step is None or not isinstance(render_step.result, dict):
            return None
        data = render_step.result
        path = Path(str(data.get("output_path", "")))
        errors: list[str] = []
        header_valid = False
        dimensions = (0, 0)
        file_size = 0
        if path.is_file():
            file_size = path.stat().st_size
            with path.open("rb") as handle:
                header = handle.read(24)
            header_valid = header[:8] == b"\x89PNG\r\n\x1a\n"
            if header_valid and len(header) >= 24:
                dimensions = struct.unpack(">II", header[16:24])
        else:
            errors.append("Preview file does not exist")
        expected_raw = data.get("resolution", [0, 0])
        expected = (int(expected_raw[0]), int(expected_raw[1]))
        if not header_valid:
            errors.append("PNG header is invalid")
        if file_size <= 32:
            errors.append("PNG file is empty or too small")
        if dimensions != expected:
            errors.append("PNG dimensions do not match the render result")
        light_names = {
            step.arguments["name"]
            for step in plan.steps if step.tool_name == "create_light"
        }
        camera_names = {
            step.arguments["name"]
            for step in plan.steps if step.tool_name == "set_camera"
        }
        missing = set(scene_validation.missing_objects)
        stats_data = data.get("content_stats")
        content_stats = None
        if isinstance(stats_data, dict):
            from core.visual_models import RenderContentStats
            content_stats = RenderContentStats(
                float(stats_data["luminance_min"]),
                float(stats_data["luminance_max"]),
                float(stats_data["luminance_mean"]),
                float(stats_data["luminance_stddev"]),
                tuple(float(v) for v in stats_data["background_rgb"]),
                float(stats_data["changed_pixel_percentage"]),
                bool(stats_data["content_valid"]),
                float(stats_data.get("blank_space_percentage", 0)),
                float(stats_data.get("lower_region_content_percentage", 0)),
                float(stats_data.get("center_region_content_percentage", 0)),
                float(stats_data.get("side_region_content_percentage", 0)),
                float(stats_data.get("edge_density_top", 0)),
                float(stats_data.get("edge_density_center", 0)),
                float(stats_data.get("edge_density_bottom", 0)),
            )
            if not content_stats.content_valid:
                errors.append("Preview contains no meaningful visual content")
        else:
            errors.append("Preview result has no pixel-content statistics")
        return RenderValidationResult(
            valid=not errors and scene_validation.valid,
            output_path=str(path),
            png_header_valid=header_valid,
            dimensions=dimensions,
            expected_dimensions=expected,
            file_size=file_size,
            active_camera_exists=bool(camera_names) and not (camera_names & missing),
            expected_lights_exist=bool(light_names) and not (light_names & missing),
            expected_objects_preserved=not scene_validation.unexpected_removed_objects,
            content_stats=content_stats,
            errors=tuple(errors),
        )

    async def _call(
        self, name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]:
        return await asyncio.wait_for(
            self.mcp.call_tool(name, arguments),
            timeout=self.per_tool_timeout,
        )
