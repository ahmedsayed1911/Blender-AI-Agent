"""Confirmed Qwen -> MCP -> Blender primitive-design demo."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time

from core.config import RuntimeConfig
from core.bridge.socket_bridge import SocketBridge
from core.serialization import to_json_compatible
from design_runtime.executor import DesignExecutor
from design_runtime.planning import (
    PlanValidationError,
    concise_plan,
    is_affirmative_confirmation,
    parse_design_plan,
    validate_design_plan,
)
from mcp_client.client import MCPClient
from ollama_adapter.client import OllamaAdapter
from design_intelligence import (
    build_quality_report, compile_component_plan, create_component_plan,
    parse_design_intent, resolve_room_specification, resolve_style,
    validate_layout,
)


async def run(
    prompt: str, *, confirmed: bool = False, render_preview: bool = False,
    intelligent: bool = False,
) -> int:
    config = RuntimeConfig.from_env()
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(levelname)s %(message)s",
    )
    log = logging.getLogger("design-demo")
    started = time.monotonic()
    adapter = OllamaAdapter(config)
    async with MCPClient(config=config) as mcp:
        tools = await mcp.list_tools()
        log.info("Discovered tools: %s", ", ".join(tool["name"] for tool in tools))
        semantic_plan = None
        layout_result = None
        if intelligent:
            intent_text = await adapter.extract_design_intent(prompt)
            intent = parse_design_intent(prompt, intent_text)
            style = resolve_style(intent.style)
            room = resolve_room_specification(intent)
            semantic_plan = create_component_plan(
                intent, room, style, max_components=config.max_components
            )
            layout_result = validate_layout(semantic_plan)
            if not layout_result.valid:
                raise PlanValidationError(
                    "Semantic layout rejected: "
                    + "; ".join(layout_result.violations)
                )
            plan = compile_component_plan(
                semantic_plan, render_preview=render_preview,
                max_objects=config.max_generated_objects,
                max_steps=config.max_plan_steps,
            )
            print("\nDesign intent:", to_json_compatible(intent))
            print("Room specification:", to_json_compatible(room))
            print("Style profile:", style.style_name)
            print("Layout score:", layout_result.total_score)
            print("Assumptions:", list(intent.assumptions))
        else:
            plan_text = await adapter.generate_design_plan(
                prompt, tools, visual_mode=render_preview
            )
            try:
                plan = parse_design_plan(plan_text)
            except PlanValidationError:
                log.error("Rejected Qwen plan JSON: %s", plan_text[:8000])
                raise
        validate_design_plan(plan, tools, max_steps=config.max_plan_steps)
        log.info("Plan %s validated (%d steps)", plan.plan_id, len(plan.steps))
        print(concise_plan(plan))
        if not confirmed:
            answer = input("\nExecute this plan? [y/N] ").strip().lower()
            if not is_affirmative_confirmation(answer):
                print("Design execution declined; Blender was not mutated.")
                return 2
        log.info("Confirmation: approved%s", " via --yes" if confirmed else "")
        transaction = SocketBridge(
            config.blender_host, config.blender_port, config.blender_timeout
        )
        transaction.begin_design_transaction()

        async def rollback(_plan, _before):
            log.warning("Attempting controlled Blender compensation rollback")
            verified = await asyncio.to_thread(
                transaction.rollback_design_transaction
            )
            return verified, "" if verified else "rollback snapshot mismatch"

        executor = DesignExecutor(
            mcp,
            per_tool_timeout=config.per_tool_timeout,
            plan_timeout=config.complete_plan_timeout,
            transform_tolerance=config.transform_tolerance,
            rollback=rollback if config.rollback_enabled else None,
        )
        result = await executor.execute(plan)
        for step in result.steps:
            log.info("Step %s: %s", step.step_id, step.status)
        if not result.success:
            print(f"Design execution failed: {result.error}", file=sys.stderr)
            if result.validation is not None:
                print(
                    "Validation details: "
                    f"{to_json_compatible(result.validation)}",
                    file=sys.stderr,
                )
            if result.rollback_attempted:
                print(
                    f"Rollback verified: {result.rollback_verified}",
                    file=sys.stderr,
                )
            if result.final_status in {
                "RENDER_CONFIGURATION_FAILED", "RENDER_FAILED"
            }:
                transaction.commit_design_transaction()
            return 1
        transaction.commit_design_transaction()
        execution_data = to_json_compatible(result)
        validation_data = to_json_compatible(result.validation)
        final = await adapter.summarize_design(
            prompt, execution_data, validation_data
        )
        print("\nDesign validation:", validation_data)
        if result.render_validation is not None:
            print(
                "\nRender integrity validation:",
                to_json_compatible(result.render_validation),
            )
        if semantic_plan is not None and layout_result is not None:
            quality = build_quality_report(
                semantic_plan, layout_result,
                existing_names=set(result.validation.expected_objects),
                render_content_valid=bool(
                    result.render_validation
                    and result.render_validation.valid
                ),
            )
            print("\nDesign quality report:", to_json_compatible(quality))
        print("\nQwen response:", final)
        print(f"\nTotal duration: {time.monotonic() - started:.2f}s")
        return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description="Generate a confirmed primitive-only Blender design"
    )
    parser.add_argument("prompt")
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Explicitly approve execution without an interactive prompt",
    )
    parser.add_argument(
        "--intelligent",
        action="store_true",
        help="Use Qwen intent extraction plus deterministic semantic layout",
    )
    parser.add_argument(
        "--render-preview",
        action="store_true",
        help="Request the safe organized Phase 2 preview-render workflow",
    )
    args = parser.parse_args()
    try:
        return asyncio.run(run(
            args.prompt,
            confirmed=args.yes,
            render_preview=args.render_preview,
            intelligent=args.intelligent,
        ))
    except (PlanValidationError, Exception) as exc:  # noqa: BLE001
        print(f"Design demo failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
