"""Read-only vision review of generated motion.

Each clip is reduced to a contact sheet of its phases and shown to the critic,
which scores how the motion *reads*. Vision never touches Blender and never
decides acceptance on its own -- the deterministic validators do that.

    python scripts/motion_vision_review.py [runs]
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
from scripts.motion_contact_sheet import build_sheet  # noqa: E402
from vision_engine.prompts import SYSTEM_PROMPT  # noqa: E402

VIDEOS = PROJECT / "artifacts" / "videos"
SHEETS = PROJECT / "artifacts" / "motion"

CATEGORIES = (
    "pose_readability", "silhouette_change", "limb_separation",
    "foot_contact_appearance", "action_progression",
    "secondary_motion_readability", "framing", "visual_energy",
)
_SCORE = {"type": "number", "minimum": 0, "maximum": 1}
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["scores", "summary"],
    "properties": {
        "scores": {
            "type": "object", "additionalProperties": False,
            "required": list(CATEGORIES),
            "properties": {name: _SCORE for name in CATEGORIES},
        },
        "summary": {"type": "string", "maxLength": 600},
        "weakest": {"type": "string", "maxLength": 80},
    },
}
INSTRUCTIONS = (
    "This image is a contact sheet: frames sampled in order from one animation "
    "clip of a procedurally generated 3D subject. Judge the MOTION the "
    "sequence shows, not the modelling.\n"
    "pose_readability: are individual poses clear?\n"
    "silhouette_change: does the outline change meaningfully across frames?\n"
    "limb_separation: are limbs and wings distinguishable rather than merged?\n"
    "foot_contact_appearance: do feet appear planted rather than skating "
    "(score 0.5 if the subject has no feet)?\n"
    "action_progression: does the sequence read as one action with a "
    "beginning, middle and end?\n"
    "secondary_motion_readability: do trailing parts -- tail, wing tips -- "
    "visibly lag the body (0.5 if none exist)?\n"
    "framing: is the subject well placed in frame?\n"
    "visual_energy: does the motion carry conviction?\n"
    "Report visible evidence only. Name the weakest category in 'weakest'."
)

CLIPS = [
    "m16b-dragon-wing-flap", "m16b-dragon-walk", "m16b-dragon-reference-action",
    "m16b-robot-walk", "m16b-robot-wave", "m16b-robot-point",
    "m16b-spaceship-flight", "m16b-sword-cinematic", "m16b-castle-cinematic",
    "m16b-dragon-demo",
]
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 2


def payload(sheet: Path, model: str, subject: str) -> dict:
    import base64

    image = base64.b64encode(sheet.read_bytes()).decode("ascii")
    return {
        "model": model, "stream": False, "keep_alive": "30m", "format": SCHEMA,
        "messages": [{
            "role": "user", "images": [image],
            "content": f"{SYSTEM_PROMPT}\nClip: {subject}\n{INSTRUCTIONS}",
        }],
    }


async def main() -> int:
    config = RuntimeConfig.from_env()
    model = config.vision_critic_model or "qwen3-vl:8b"
    record: dict[str, list[dict]] = {}
    print(f"model={model} runs_per_clip={RUNS}")

    async with httpx.AsyncClient(
        base_url=config.ollama_base_url, timeout=config.vision_timeout,
    ) as client:
        for name in CLIPS:
            video = VIDEOS / f"{name}.mp4"
            if not video.is_file():
                print(f"{name}: SKIPPED (no video)")
                continue
            sheet = build_sheet(video, columns=6, rows=3)
            record[name] = []
            for run in range(1, RUNS + 1):
                try:
                    response = await client.post(
                        "/api/chat", json=payload(sheet, model, name)
                    )
                    response.raise_for_status()
                    decoded = json.loads(response.json()["message"]["content"])
                    scores = {
                        key: float(decoded["scores"][key]) for key in CATEGORIES
                    }
                except Exception as exc:
                    print(f"{name} run{run}: FAILED {type(exc).__name__}")
                    record[name].append({"run": run, "error": str(exc)[:160]})
                    continue
                mean = round(sum(scores.values()) / len(scores), 4)
                record[name].append({
                    "run": run, "scores": scores, "mean": mean,
                    "summary": decoded.get("summary", "")[:600],
                    "weakest": decoded.get("weakest", ""),
                })
                print(f"{name} run{run}: mean={mean:.2f} "
                      f"weakest={decoded.get('weakest', '')}")

    print("\n=== every raw run retained ===")
    summary = {}
    for name, runs in record.items():
        scored = [r for r in runs if "scores" in r]
        if not scored:
            continue
        entry = {"runs": len(scored)}
        for category in CATEGORIES:
            values = [r["scores"][category] for r in scored]
            entry[category] = {
                "runs": values, "median": statistics.median(values),
                "mean": round(statistics.fmean(values), 3),
                "range": round(max(values) - min(values), 3),
            }
        means = [r["mean"] for r in scored]
        entry["overall"] = {
            "runs": means, "median": statistics.median(means),
            "mean": round(statistics.fmean(means), 3),
        }
        summary[name] = entry
        print(f"{name:32s} overall_median={entry['overall']['median']:.2f} "
              f"silhouette={entry['silhouette_change']['median']:.2f} "
              f"secondary={entry['secondary_motion_readability']['median']:.2f} "
              f"contact={entry['foot_contact_appearance']['median']:.2f}")

    destination = SHEETS / "motion_vision_review.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps({"raw": record, "summary": summary}, indent=1),
        encoding="utf-8",
    )
    print(f"\nWrote all runs to {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
