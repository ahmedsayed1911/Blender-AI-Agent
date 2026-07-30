"""Run the read-only refinement critic N times and record every raw run.

The critic is stochastic. Rather than discard runs or redefine the gate, this
records all of them so the spread itself is part of the evidence. Nothing here
mutates Blender; vision only ever reads images and returns scores.
"""
from __future__ import annotations

import asyncio
import json
import statistics
import sys
from pathlib import Path

import httpx

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from core.config import RuntimeConfig  # noqa: E402
from vision_engine.refinement_critique import (  # noqa: E402
    REFINEMENT_CATEGORIES, build_refinement_payload,
    decode_refinement_comparison,
)

RENDERS = PROJECT / "artifacts" / "m15_renders"

# subject -> (pre-Gate-A baseline, Gate A render). The watchtower has no
# baseline: its layout did not exist before Milestone 16, so there is nothing
# honest to compare it against. It is reported as such rather than compared
# against an unrelated building.
CASES = {
    "sword": ("m15-sword-before.png", "m16-sword-gatea.png"),
    "robot": ("m15-robot-before.png", "m16-robot-gatea.png"),
    "spaceship": ("m15-spaceship-before.png", "m16-spaceship-gatea.png"),
    "castle": ("m15-castle-before.png", "m16-castle-gatea.png"),
    "dragon": ("m15-dragon-before.png", "m16-dragon-gatea.png"),
}
NO_BASELINE = ("watchtower",)

RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 5


async def main() -> int:
    config = RuntimeConfig.from_env()
    model = config.vision_comparator_model or "qwen3-vl:8b"
    record: dict[str, list[dict]] = {}
    print(f"model={model} runs_per_case={RUNS}")

    async with httpx.AsyncClient(
        base_url=config.ollama_base_url, timeout=config.vision_timeout,
    ) as client:
        for case, (before_name, after_name) in CASES.items():
            before, after = RENDERS / before_name, RENDERS / after_name
            if not (before.is_file() and after.is_file()):
                print(f"{case}: SKIPPED (missing renders)")
                continue
            record[case] = []
            # Inference runs serially: this workstation cannot hold two vision
            # models in flight without thrashing.
            for run in range(1, RUNS + 1):
                try:
                    payload = build_refinement_payload(
                        before, after, model=model, subject=case,
                    )
                    response = await client.post("/api/chat", json=payload)
                    response.raise_for_status()
                    comparison = decode_refinement_comparison(
                        json.loads(response.json()["message"]["content"]),
                        subject=case, model=model,
                    )
                except Exception as exc:
                    print(f"{case} run{run}: FAILED {type(exc).__name__}")
                    record[case].append({"run": run, "error": str(exc)[:160]})
                    continue
                record[case].append({
                    "run": run,
                    "improved": comparison.improved,
                    "after_scores": comparison.after_scores,
                    "before_scores": comparison.before_scores,
                    "after_mean": comparison.after_mean,
                    "before_mean": comparison.before_mean,
                    "summary": comparison.summary,
                    "regressions": list(comparison.regressions),
                })
                print(
                    f"{case} run{run}: primitive_appearance="
                    f"{comparison.after_scores['primitive_appearance']:.2f} "
                    f"after_mean={comparison.after_mean:.2f} "
                    f"before_mean={comparison.before_mean:.2f} "
                    f"improved={comparison.improved}"
                )

    print("\n=== every raw run retained ===")
    summary: dict[str, dict] = {}
    for case, runs in record.items():
        scored = [entry for entry in runs if "after_scores" in entry]
        if not scored:
            continue
        case_summary: dict[str, object] = {
            "runs": len(scored),
            "failed_runs": len(runs) - len(scored),
            "improved_count": sum(1 for e in scored if e["improved"]),
        }
        for category in REFINEMENT_CATEGORIES:
            values = [entry["after_scores"][category] for entry in scored]
            case_summary[category] = {
                "runs": values,
                "mean": round(statistics.fmean(values), 3),
                "median": statistics.median(values),
                "min": min(values),
                "max": max(values),
                "range": round(max(values) - min(values), 3),
            }
        means = [entry["after_mean"] for entry in scored]
        case_summary["overall_after_mean"] = {
            "runs": means,
            "mean": round(statistics.fmean(means), 3),
            "median": statistics.median(means),
            "range": round(max(means) - min(means), 3),
        }
        summary[case] = case_summary
        primitive = case_summary["primitive_appearance"]
        print(
            f"{case:10s} primitive_appearance runs={primitive['runs']} "
            f"median={primitive['median']:.2f} mean={primitive['mean']:.2f} "
            f"range={primitive['range']:.2f} | overall_mean="
            f"{case_summary['overall_after_mean']['mean']:.2f} "
            f"improved={case_summary['improved_count']}/{len(scored)}"
        )
    for case in NO_BASELINE:
        print(f"{case:10s} no pre-Gate-A baseline exists; not compared")

    destination = RENDERS / "gate_a_vision_runs.json"
    destination.write_text(
        json.dumps({
            "raw": record, "summary": summary,
            "no_baseline": list(NO_BASELINE),
        }, indent=1),
        encoding="utf-8",
    )
    print(f"\nWrote all runs to {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
