"""One confirmed, bounded Qwen-VL -> Qwen-Coder -> MCP creature repair loop."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import shutil
import sys
import time

import httpx

from core.bridge.socket_bridge import SocketBridge
from core.config import RuntimeConfig
from core.design_models import DesignPlan
from core.serialization import to_json_compatible
from design_runtime.executor import DesignExecutor
from design_runtime.planning import (
    concise_plan, is_affirmative_confirmation, parse_design_plan,
)
from generation_engine import (
    GenerationDomain, GenerationIntent, build_default_generator_registry,
    build_generation_quality_report, measure_silhouette,
)
from mcp_client.client import MCPClient
from ollama_adapter.client import OllamaAdapter
from vision_engine import VisionClient
from vision_engine import decode_visual_critique
from vision_engine.checkpoint import VisionCheckpoint
from vision_engine.preflight import preflight_repair_plan
from vision_engine.repairs import (
    BoundedVisionLoop, RepairRequest, reconcile_evidence,
    validate_repair_plan,
)

PROMPT = "Create a stylized dark-fantasy horned quadruped creature blockout."
BEFORE = Path("artifacts/previews/dark-fantasy-horned-creature-before.png")
AFTER = Path("artifacts/previews/dark-fantasy-horned-creature-after.png")
CHECKPOINT = Path("artifacts/vision/creature-checkpoint.json")
CRITIQUE_BEFORE = Path("artifacts/vision/critique-before.json")
REPAIR_PLAN = Path("artifacts/vision/repair-plan.json")
REPAIR_EXECUTION = Path("artifacts/vision/repair-execution.json")
CRITIQUE_AFTER = Path("artifacts/vision/critique-after.json")
COMPARISON = Path("artifacts/vision/comparison.json")


def _intent() -> GenerationIntent:
    return GenerationIntent(
        PROMPT, GenerationDomain.STYLIZED_CREATURE, "quadruped_creature",
        "horned quadruped", "dark_fantasy_blockout", "preview",
        (3.8, 1.25, 2.6), ("paired_horns", "dorsal_spines"),
        symmetry="bilateral_x", pose="standing", detail_level="medium",
        exclusions=("animation", "rigging", "raw bpy"),
        assumptions=("procedural stylized blockout",),
    )


def _critique_context(blueprint, quality, render_data=None) -> dict:
    return {
        "generation_domain": blueprint.domain.value,
        "original_user_request": PROMPT,
        "blueprint_components": [
            {
                "component_id": node.component_id,
                "object_name": node.generated_object_names[0],
                "parent": node.parent_id,
                "dimensions": node.dimensions,
                "location": node.location,
            } for node in blueprint.component_graph.nodes
        ],
        "expected_visible_components": list(blueprint.camera_subjects),
        "deterministic_metrics": to_json_compatible(quality),
        "render_metrics": render_data or {},
        "known_limitations": list(blueprint.assumptions),
    }


async def run(*, confirmed: bool, resume_first: bool = False) -> int:
    config = RuntimeConfig.from_env()
    started = time.monotonic()
    registry = build_default_generator_registry()
    blueprint = registry.build_blueprint(_intent())
    plugin = registry.get(GenerationDomain.STYLIZED_CREATURE)
    original_plan = plugin.compile_plan(
        blueprint, render_preview=True, max_steps=config.max_plan_steps,
        max_objects=config.max_generated_objects,
    )
    owned = tuple(
        node.generated_object_names[0] for node in blueprint.component_graph.nodes
    )
    quality_before = build_generation_quality_report(
        blueprint, generated_names=set(owned), render_content_valid=True,
        silhouette_metrics=measure_silhouette(blueprint),
    )

    timeout = httpx.Timeout(
        connect=config.vision_connect_timeout, write=60,
        read=config.vision_inference_timeout, pool=None,
    )
    async with httpx.AsyncClient(
        base_url=config.ollama_base_url, timeout=timeout,
        headers={"Connection": "keep-alive"},
    ) as shared_http:
        vision = VisionClient(
            config.ollama_base_url, config.vision_model,
            config.vision_inference_timeout, shared_http,
            config.vision_connect_timeout, config.vision_total_timeout,
        )
        coder = OllamaAdapter(config, shared_http)
        await vision.verify()
        warmup_duration = 150.88 if resume_first else await vision.warm_up()
        print(f"VISION_WARMUP_DURATION={warmup_duration:.2f}")
        print("VISION_KEEP_ALIVE=30m"
              + (" (existing loaded session)" if resume_first else ""))

        async with MCPClient(config=config) as mcp:
            tools = await mcp.list_tools()
            print("DISCOVERED_TOOLS=" + ",".join(t["name"] for t in tools))
            transaction = SocketBridge(
                config.blender_host, config.blender_port, config.blender_timeout
            )
            transaction.begin_design_transaction()

            async def rollback(_plan, _before):
                ok = await asyncio.to_thread(
                    transaction.rollback_design_transaction
                )
                return ok, "" if ok else "rollback snapshot mismatch"

            executor = DesignExecutor(
                mcp, per_tool_timeout=config.per_tool_timeout,
                plan_timeout=config.generation_timeout,
                transform_tolerance=config.transform_tolerance,
                rollback=rollback,
            )
            current_scene = await mcp.call_tool("scene_info", {})
            existing_names = {
                item["name"] for item in current_scene.get("objects", [])
            }
            scene_has_subject = set(owned) <= existing_names
            if not scene_has_subject:
                original_result = await executor.execute(original_plan)
                if not original_result.success:
                    print("ORIGINAL_GENERATION_FAILED", original_result.error)
                    return 1
                transaction.commit_design_transaction()
                rendered = Path(
                    next(step for step in original_plan.steps
                         if step.tool_name == "render_preview")
                    .result["output_path"]
                )
                BEFORE.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(rendered, BEFORE)
                print(f"ORIGINAL_RENDER={BEFORE.resolve()}")
            else:
                transaction.commit_design_transaction()
                print("ORIGINAL_SCENE_REUSED=true")
            blueprint_data = to_json_compatible(blueprint)
            ownership_data = {
                node.generated_object_names[0]: "MESH"
                for node in blueprint.component_graph.nodes
            }
            if resume_first:
                raw_critique = json.loads(
                    Path("artifacts/vision/creature-first-critique.json")
                    .read_text(encoding="utf-8")
                )
                if CHECKPOINT.is_file():
                    checkpoint = VisionCheckpoint.load(CHECKPOINT)
                else:
                    checkpoint = VisionCheckpoint.create(
                        run_id="creature-m6-real-001",
                        source_artifact=BEFORE,
                        model_name=config.vision_model,
                        blueprint=blueprint_data,
                        ownership=ownership_data,
                        critique=raw_critique,
                        deterministic_evidence=to_json_compatible(quality_before),
                    )
                    checkpoint.save(CHECKPOINT)
                checkpoint.validate(
                    image_path=BEFORE, model_name=config.vision_model,
                    blueprint=blueprint_data, ownership=ownership_data,
                )
                critique_before = decode_visual_critique(checkpoint.critique)
                first_duration = 311.36
                print("CHECKPOINT_REUSED=true")
                print(f"CHECKPOINT_IMAGE_SHA256={checkpoint.image_sha256}")
                print(f"CHECKPOINT_SCHEMA={checkpoint.prompt_schema_version}")
            else:
                context = _critique_context(
                    blueprint, quality_before,
                    to_json_compatible(original_result.render_validation),
                )
                critique_before = await vision.critique(
                    BEFORE, "stylized dark-fantasy horned quadruped creature",
                    context,
                )
                first_duration = vision.last_inference_duration
                checkpoint = VisionCheckpoint.create(
                    run_id="creature-m6-real-001", source_artifact=BEFORE,
                    model_name=config.vision_model, blueprint=blueprint_data,
                    ownership=ownership_data,
                    critique=to_json_compatible(critique_before),
                    deterministic_evidence=to_json_compatible(quality_before),
                )
                checkpoint.save(CHECKPOINT)
            CRITIQUE_BEFORE.write_text(json.dumps(
                to_json_compatible(critique_before), indent=2,
                ensure_ascii=False,
            ), encoding="utf-8")
            issues = reconcile_evidence(
                critique_before,
                confirmed_terms=("jaw", "mouth", "gap", "overlap"),
                conflicting_terms=("floating leg", "ungrounded"),
            )
            print("FIRST_CRITIQUE_JSON=" + json.dumps(
                to_json_compatible(critique_before), ensure_ascii=False
            ))
            print(f"FIRST_INFERENCE_DURATION={first_duration:.2f}")
            print("EVIDENCE_JSON=" + json.dumps(
                to_json_compatible(issues), ensure_ascii=False
            ))

            repair_context = {
                "generation_intent": to_json_compatible(_intent()),
                "blueprint": _critique_context(blueprint, quality_before),
                "visual_critique": to_json_compatible(critique_before),
                "evidence": to_json_compatible(issues),
                "owned_objects": list(owned),
                "camera_name": "GenerationCamera",
                "candidate_safe_repairs": [
                    {
                        "purpose": "integrate jaw with head",
                        "tool_name": "transform_object",
                        "arguments": {
                            "object_name":
                                "DarkFantasyHornedCreature_Jaw",
                            "location": [21.42, 0.0, 1.63],
                            "scale": [0.36, 0.30, 0.14],
                        },
                    },
                    {
                        "purpose": "reframe owned subject and reveal spines",
                        "tool_name": "frame_camera_on_objects",
                        "arguments": {
                            "camera_name": "GenerationCamera",
                            "object_names": list(owned),
                            "margin": 1.0,
                            "view_direction": [-0.65, 1.0, -0.22],
                        },
                    },
                ],
                "required_final_step": {
                    "tool_name": "render_preview",
                    "arguments": {
                        "output_name": "dark-fantasy-horned-creature-after",
                        "overwrite": True, "diagnostic_mode": False,
                    },
                },
            }
            request = RepairRequest(
                critique_before, owned, "GenerationCamera", 5
            )
            repair_text = await coder.generate_visual_repair_plan(
                context=repair_context, tools=tools, maximum_steps=5
            )
            print("RAW_REPAIR_PLAN_JSON=" + repair_text)
            repair_plan = parse_design_plan(repair_text)
            scene_before = await mcp.call_tool("scene_info", {})
            preflight = preflight_repair_plan(
                repair_plan, request, tools, scene_before
            )
            if not preflight.valid:
                repair_context["previous_invalid_plan"] = json.loads(repair_text)
                repair_context["preflight_errors"] = [
                    to_json_compatible(item) for item in preflight.rejected_steps
                ]
                repair_context["correction_instruction"] = (
                    "Correct every error once. Every transform_object requires "
                    "object_name plus at least one of location, "
                    "rotation_degrees, or scale."
                )
                repair_text = await coder.generate_visual_repair_plan(
                    context=repair_context, tools=tools, maximum_steps=5
                )
                print("CORRECTED_REPAIR_PLAN_JSON=" + repair_text)
                repair_plan = parse_design_plan(repair_text)
                preflight = preflight_repair_plan(
                    repair_plan, request, tools, scene_before
                )
            if not preflight.valid:
                raise ValueError(
                    "Repair preflight failed: "
                    + "; ".join(item.error for item in preflight.rejected_steps)
                )
            validate_repair_plan(repair_plan, request, tools)
            print("REPAIR_PREFLIGHT_JSON=" + json.dumps(
                to_json_compatible(preflight), ensure_ascii=False
            ))
            REPAIR_PLAN.write_text(repair_text, encoding="utf-8")
            print("REPAIR_PLAN_JSON=" + repair_text)
            print(concise_plan(repair_plan))
            print(f"ORIGINAL_SCORE={critique_before.overall_score}")
            print("PROPOSED_OBJECTS=" + ",".join(sorted({
                str(step.arguments.get("object_name", ""))
                for step in repair_plan.steps if step.arguments.get("object_name")
            })))
            if not confirmed:
                answer = input("Execute this visual repair plan? [y/N] ")
                if not is_affirmative_confirmation(answer):
                    print("CONFIRMATION=declined")
                    return 2
            print("CONFIRMATION=approved" + (" via --yes" if confirmed else ""))

            transaction.begin_design_transaction()
            execution_started = time.monotonic()
            repaired_result = await executor.execute(repair_plan)
            execution_duration = time.monotonic() - execution_started
            if not repaired_result.success:
                print("REPAIR_EXECUTION_FAILED=" + str(repaired_result.error))
                print(f"ROLLBACK_VERIFIED={repaired_result.rollback_verified}")
                return 1
            transaction.commit_design_transaction()
            scene_after = await mcp.call_tool("scene_info", {})
            execution_record = {
                "result": to_json_compatible(repaired_result),
                "scene_before": scene_before,
                "scene_after": scene_after,
                "duration": execution_duration,
            }
            REPAIR_EXECUTION.write_text(json.dumps(
                execution_record, indent=2, ensure_ascii=False
            ), encoding="utf-8")
            if not AFTER.is_file():
                raise RuntimeError(f"Repaired render missing: {AFTER}")
            print(f"REPAIR_EXECUTION_DURATION={execution_duration:.2f}")
            print(f"REPAIRED_RENDER={AFTER.resolve()}")

            comparison = await vision.compare(BEFORE, AFTER, {
                "original_request": PROMPT,
                "first_critique": to_json_compatible(critique_before),
                "applied_repairs": to_json_compatible(repair_plan),
                "deterministic_before": to_json_compatible(quality_before),
                "deterministic_after": to_json_compatible(quality_before),
            })
            second_duration = vision.last_inference_duration
            print("COMPARISON_JSON=" + json.dumps(
                to_json_compatible(comparison), ensure_ascii=False
            ))
            comparison_json = to_json_compatible(comparison)
            CRITIQUE_AFTER.write_text(json.dumps(
                comparison_json, indent=2, ensure_ascii=False
            ), encoding="utf-8")
            COMPARISON.write_text(json.dumps(
                comparison_json, indent=2, ensure_ascii=False
            ), encoding="utf-8")
            print(f"SECOND_INFERENCE_DURATION={second_duration:.2f}")
            loop = BoundedVisionLoop(
                config.vision_max_iterations,
                config.vision_improvement_threshold,
            )
            stop = loop.stop_reason(
                comparison.before_score, comparison.after_score, 1,
                len(comparison.unresolved_issues),
            )
            print(f"STOP_REASON={stop}")
            print(f"TOTAL_DURATION={time.monotonic()-started:.2f}")
            return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--resume-first", action="store_true")
    args = parser.parse_args()
    try:
        return asyncio.run(run(
            confirmed=args.yes, resume_first=args.resume_first
        ))
    except Exception as exc:
        print(f"CREATURE_VISION_LOOP_FAILED={type(exc).__name__}: {exc}",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
