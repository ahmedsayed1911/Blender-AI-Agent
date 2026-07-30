"""Confirmed Qwen -> generator plugin -> MCP -> Blender generation demo."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time

from core.bridge.socket_bridge import SocketBridge
from core.config import RuntimeConfig
from core.serialization import to_json_compatible
from design_runtime.executor import DesignExecutor
from design_runtime.planning import (
    concise_plan, is_affirmative_confirmation, validate_design_plan,
)
from generation_engine import (
    build_default_generator_registry, build_generation_quality_report,
    measure_silhouette, parse_generation_intent,
)
from mcp_client.client import MCPClient
from ollama_adapter.client import OllamaAdapter


def _hierarchy(blueprint) -> list[str]:
    children: dict[str | None, list] = {}
    for node in blueprint.component_graph.nodes:
        children.setdefault(node.parent_id, []).append(node)
    result: list[str] = []

    def visit(component_id: str, depth: int) -> None:
        node = next(
            item for item in blueprint.component_graph.nodes
            if item.component_id == component_id
        )
        result.append("  "*depth + f"- {node.component_id} ({node.semantic_role})")
        for child in children.get(component_id, ()):
            visit(child.component_id, depth+1)

    visit(blueprint.root_component, 0)
    return result


async def run(prompt: str, *, confirmed: bool = False) -> int:
    config = RuntimeConfig.from_env()
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(levelname)s %(message)s",
    )
    started = time.monotonic()
    adapter = OllamaAdapter(config)
    intent_json = await adapter.extract_generation_intent(prompt)
    intent = parse_generation_intent(
        prompt, intent_json, allow_classification_correction=True
    )
    enabled = {
        value.strip() for value in config.enabled_generation_domains.split(",")
    }
    if intent.domain.value not in enabled:
        raise ValueError(f"Generation domain disabled: {intent.domain.value}")
    registry = build_default_generator_registry()
    blueprint = registry.build_blueprint(intent)
    plugin = registry.get(intent.domain)
    plan = plugin.compile_plan(
        blueprint, render_preview=True, max_steps=config.max_plan_steps,
        max_objects=config.max_generated_objects,
    )
    print("\nGeneration intent:", to_json_compatible(intent))
    print("Selected generator:", plugin.name, plugin.version)
    print("Known limitations:", list(plugin.limitations))
    print("Blueprint hierarchy:\n" + "\n".join(_hierarchy(blueprint)))
    print("Blueprint component count:", len(blueprint.component_graph.nodes))
    print("Estimated plan steps:", len(plan.steps))
    async with MCPClient(config=config) as mcp:
        tools = await mcp.list_tools()
        missing = set(plugin.required_tools) - {
            item["name"] for item in tools
        }
        if missing:
            raise ValueError(
                "Required safe tools unavailable: " + ", ".join(sorted(missing))
            )
        validate_design_plan(plan, tools, max_steps=config.max_plan_steps)
        print(concise_plan(plan))
        if not confirmed:
            answer = input("\nExecute this generation plan? [y/N] ")
            if not is_affirmative_confirmation(answer):
                print("Generation declined; Blender was not mutated.")
                return 2
        print("Confirmation: approved" + (" via --yes" if confirmed else ""))
        transaction = SocketBridge(
            config.blender_host, config.blender_port, config.blender_timeout
        )
        transaction.begin_design_transaction()

        async def rollback(_plan, _before):
            verified = await asyncio.to_thread(
                transaction.rollback_design_transaction
            )
            return verified, "" if verified else "rollback snapshot mismatch"

        executor = DesignExecutor(
            mcp, per_tool_timeout=config.per_tool_timeout,
            plan_timeout=config.generation_timeout,
            transform_tolerance=config.transform_tolerance,
            rollback=rollback if config.rollback_enabled else None,
        )
        result = await executor.execute(plan)
        if not result.success:
            print("Generation failed:", result.error, file=sys.stderr)
            print("Rollback verified:", result.rollback_verified, file=sys.stderr)
            return 1
        transaction.commit_design_transaction()
        quality = build_generation_quality_report(
            blueprint,
            generated_names=set(result.validation.expected_objects),
            render_content_valid=bool(
                result.render_validation and result.render_validation.valid
            ),
            silhouette_metrics=measure_silhouette(blueprint),
        )
        final = await adapter.summarize_design(
            prompt, to_json_compatible(result), to_json_compatible(quality)
        )
        print("\nGeneration validation:", to_json_compatible(result.validation))
        print("Render validation:", to_json_compatible(result.render_validation))
        print("Generation quality report:", to_json_compatible(quality))
        print("Qwen response:", final)
        print(f"Total duration: {time.monotonic()-started:.2f}s")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safe universal Blender generation demonstration"
    )
    parser.add_argument("prompt")
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()
    try:
        return asyncio.run(run(args.prompt, confirmed=args.yes))
    except Exception as exc:  # noqa: BLE001
        print(f"Generation demo failed: {type(exc).__name__}: {exc}",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
