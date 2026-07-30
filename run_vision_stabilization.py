"""Read-only Milestone 6 runtime stabilization over persisted PNG artifacts."""

from __future__ import annotations

import asyncio
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import time

import httpx

from core.config import RuntimeConfig
from core.serialization import to_json_compatible
from vision_engine import VisionClient
from vision_engine.image_comparison import compare_images
from vision_engine.runtime import (
    VisionInvocationRecord, route_model,
)

RUN_ID = "creature-m6-real-001"
BEFORE = Path("artifacts/previews/dark-fantasy-horned-creature-before.png")
AFTER = Path("artifacts/previews/dark-fantasy-horned-creature-after.png")
INVOCATIONS = Path("artifacts/vision/invocations")


async def _installed(base_url: str) -> tuple[str, set[str]]:
    async with httpx.AsyncClient(base_url=base_url, timeout=30) as client:
        version = (await client.get("/api/version")).json()["version"]
        models = {
            item["name"] for item in
            (await client.get("/api/tags")).json()["models"]
        }
    return version, models


def _record(
    role, model, paths, hashes, fallback=None, iteration=1
) -> VisionInvocationRecord:
    return VisionInvocationRecord.start(
        run_id=RUN_ID, iteration=iteration, role=role, model=model,
        source_image_ids=[path.as_posix() for path in paths],
        image_hashes=hashes, prompt_version="vision-runtime-v1",
        schema_version=(
            "visual-comparison-v1" if role == "comparator"
            else "visual-critique-v2"
        ),
        fallback_model=fallback,
    )


async def _compare(config, installed, deterministic):
    route = route_model(
        config, "comparator", installed, previous_timeout=True
    )
    candidates = [route.model]
    fallback = (
        config.vision_critic_model
        if config.vision_critic_model
        and config.vision_critic_model != route.model
        and config.vision_critic_model in installed else None
    )
    if fallback:
        candidates.append(fallback)
    errors = []
    for index, model in enumerate(candidates):
        record = _record(
            "comparator", model, [BEFORE, AFTER],
            [deterministic.before_sha256, deterministic.after_sha256],
            fallback if index == 0 else None,
        )
        started = time.monotonic()
        client = VisionClient(
            config.ollama_base_url, model,
            route.timeout if index == 0 else config.vision_fast_timeout,
            connect_timeout=config.vision_connect_timeout,
            total_timeout=max(
                route.timeout if index == 0 else config.vision_fast_timeout,
                config.vision_web_latency_budget,
            ) + 30,
            max_queue_wait=config.vision_max_queue_wait,
        )
        try:
            result = await client.compare(BEFORE, AFTER, {
                "original_request":
                    "Create a stylized dark-fantasy horned quadruped creature.",
                "first_critique": json.loads(Path(
                    "artifacts/vision/critique-before.json"
                ).read_text(encoding="utf-8")),
                "repair_plan": json.loads(Path(
                    "artifacts/vision/repair-plan.json"
                ).read_text(encoding="utf-8")),
                "deterministic_image_comparison": asdict(deterministic),
                "instruction":
                    "Image differences do not imply aesthetic improvement.",
            })
            record.queue_wait = client.last_queue_wait
            for key, value in client.last_server_timings.items():
                setattr(record, key, value)
            record.finish(
                started, result=to_json_compatible(result),
                accepted_model=model,
            )
            path = record.save(INVOCATIONS)
            return result, model, path, errors
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
            errors.append({"model": model, **error})
            record.finish(started, error=error)
            record.save(INVOCATIONS)
    raise RuntimeError("All comparator models failed: " + json.dumps(errors))


async def _critique(config, installed, path, subject, iteration):
    route = route_model(config, "critic", installed)
    record = _record(
        "critic", route.model, [path],
        [__import__("hashlib").sha256(path.read_bytes()).hexdigest()],
        route.fallback_model, iteration,
    )
    started = time.monotonic()
    client = VisionClient(
        config.ollama_base_url, route.model, route.timeout,
        connect_timeout=config.vision_connect_timeout,
        total_timeout=max(route.timeout, config.vision_web_latency_budget)+30,
        max_queue_wait=config.vision_max_queue_wait,
    )
    try:
        result = await client.critique(path, subject, {
            "mode": "read_only",
            "known_limitation": "Judge only visible evidence in this PNG.",
        })
        record.queue_wait = client.last_queue_wait
        for key, value in client.last_server_timings.items():
            setattr(record, key, value)
        record.finish(
            started, result=to_json_compatible(result),
            accepted_model=route.model,
        )
        artifact = record.save(INVOCATIONS)
        return result, record.duration, artifact
    except Exception as exc:
        record.finish(started, error={
            "type": type(exc).__name__, "message": str(exc),
        })
        record.save(INVOCATIONS)
        raise


async def main_async(*, critiques_only: bool = False) -> int:
    config = RuntimeConfig.from_env()
    version, installed = await _installed(config.ollama_base_url)
    print("OLLAMA_VERSION=" + version)
    print("INSTALLED_MODELS=" + ",".join(sorted(installed)))
    print("QUALITY_MODE=" + config.vision_quality_mode)
    deterministic = compare_images(BEFORE, AFTER)
    deterministic_path = Path(
        "artifacts/vision/deterministic-comparison.json"
    )
    deterministic_path.write_text(json.dumps(
        asdict(deterministic), indent=2
    ), encoding="utf-8")
    print("DETERMINISTIC_COMPARISON=" + json.dumps(asdict(deterministic)))
    if not critiques_only:
        comparison, accepted, invocation, failures = await _compare(
            config, installed, deterministic
        )
        comparison_data = to_json_compatible(comparison)
        Path("artifacts/vision/comparison.json").write_text(
            json.dumps(comparison_data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        reason = (
            "regression_detected" if comparison.score_delta < 0
            else "improvement_threshold_met"
            if comparison.score_delta >= config.vision_improvement_threshold
            else "no_actionable_issues"
            if not comparison.unresolved_issues else "below_threshold"
        )
        stop = {
            "run_id": RUN_ID, "iteration": 1, "reason": reason,
            "accepted_comparator_model": accepted,
            "vision_score_delta": comparison.score_delta,
            "deterministic_image_delta": asdict(deterministic),
            "render_content_valid": True,
            "regression_count": len(comparison.regressed_categories),
            "fallback_failures": failures,
        }
        Path("artifacts/vision/stop-decision.json").write_text(
            json.dumps(stop, indent=2), encoding="utf-8"
        )
        print("ACCEPTED_COMPARATOR=" + accepted)
        print("COMPARISON_JSON=" + json.dumps(comparison_data))
        print("COMPARISON_INVOCATION=" + invocation.as_posix())
        print("STOP_DECISION=" + json.dumps(stop))
    else:
        print("COMPARISON_REUSED=artifacts/vision/comparison.json")

    demos = [
        (Path("artifacts/previews/modern-desk-lamp.png"),
         "modern desk lamp", 2),
        (Path("artifacts/previews/scandinavian-living-room.png"),
         "Scandinavian living room", 3),
        (Path("artifacts/previews/minimalist-office.png"),
         "minimalist office", 4),
    ]
    for path, subject, iteration in demos:
        critique, duration, artifact = await _critique(
            config, installed, path, subject, iteration
        )
        print(
            f"SERIAL_CRITIQUE={subject}|score={critique.overall_score}|"
            f"duration={duration:.2f}|artifact={artifact.as_posix()}"
        )
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--critiques-only", action="store_true")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(
        main_async(critiques_only=args.critiques_only)
    ))
