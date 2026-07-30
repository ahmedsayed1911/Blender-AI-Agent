"""Run read-only before/after refinement comparisons on the host.

Blender's bundled Python has no HTTP client, so this runs outside Blender on
the retained M15 before/after renders. It reports raw model scores exactly as
returned -- no normalization, no rewriting.
"""

from __future__ import annotations

import asyncio
import json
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

CASES = tuple(
    (sys.argv[1].split(",")) if len(sys.argv) > 1
    else ("sword", "robot", "spaceship", "castle", "dragon")
)


async def compare_one(client, model, case, renders, context):
    before = renders / f"m15-{case}-before.png"
    after = renders / f"m15-{case}-after.png"
    if not before.is_file() or not after.is_file():
        print(f"{case}: SKIPPED (missing renders)")
        return None
    payload = build_refinement_payload(
        before, after, model=model, subject=case, context=context.get(case, {}),
    )
    response = await client.post("/api/chat", json=payload)
    response.raise_for_status()
    content = response.json()["message"]["content"]
    return decode_refinement_comparison(
        json.loads(content), subject=case, model=model,
    )


async def main() -> int:
    config = RuntimeConfig.from_env()
    # Normal comparison uses the fast critic, never the 32B model.
    model = config.vision_comparator_model or "qwen3-vl:8b"
    renders = PROJECT / "artifacts" / "m15_renders"
    context_path = PROJECT / "artifacts" / "m15_renders" / "metrics.json"
    context = (
        json.loads(context_path.read_text(encoding="utf-8"))
        if context_path.is_file() else {}
    )

    results = {}
    async with httpx.AsyncClient(
        base_url=config.ollama_base_url, timeout=config.vision_timeout,
    ) as client:
        for case in CASES:
            try:
                comparison = await compare_one(
                    client, model, case, renders, context
                )
            except Exception as exc:  # report, never fabricate
                print(f"{case}: FAILED {type(exc).__name__}: {exc}")
                continue
            if comparison is None:
                continue
            results[case] = comparison
            print(f"\n=== {case} (model={comparison.model}) ===")
            print(f"improved={comparison.improved}")
            print(f"before_mean={comparison.before_mean} "
                  f"after_mean={comparison.after_mean}")
            for name in REFINEMENT_CATEGORIES:
                before = comparison.before_scores[name]
                after = comparison.after_scores[name]
                delta = comparison.deltas[name]
                arrow = "+" if delta > 0 else ("-" if delta < 0 else "=")
                print(f"  {name:26s} {before:.2f} -> {after:.2f}  {arrow}{abs(delta):.2f}")
            if comparison.regressions:
                print(f"  regressions: {list(comparison.regressions)}")
            print(f"  summary: {comparison.summary[:220]}")

    suffix = "-".join(CASES) if len(CASES) <= 2 else "all"
    destination = renders / f"refinement_vision_{suffix}.json"
    destination.write_text(json.dumps({
        case: {
            "model": item.model,
            "improved": item.improved,
            "before_scores": item.before_scores,
            "after_scores": item.after_scores,
            "deltas": item.deltas,
            "before_mean": item.before_mean,
            "after_mean": item.after_mean,
            "regressions": list(item.regressions),
            "summary": item.summary,
        }
        for case, item in results.items()
    }, indent=1), encoding="utf-8")
    print(f"\nWrote {len(results)} comparisons to {destination}")
    return 0 if results else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
