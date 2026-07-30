"""Refinement-oriented read-only critique.

Extends the existing vision boundary with categories that speak to shape
quality rather than framing: whether an object still reads as assembled
primitives, whether its forms integrate, whether details are distributed
sensibly. The model only ever returns scores and prose -- it cannot emit
tools, code, or Blender operations, and nothing here mutates the scene.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from pathlib import Path

from .prompts import SYSTEM_PROMPT

# Every category is scored 0..1 on both renders. Names are fixed; the model
# cannot introduce new ones.
REFINEMENT_CATEGORIES = (
    "primitive_appearance",
    "form_integration",
    "silhouette_quality",
    "transition_quality",
    "detail_distribution",
    "focal_hierarchy",
    "surface_coherence",
    "mechanical_readability",
    "organic_continuity",
    "architectural_depth",
)

_SCORE = {"type": "number", "minimum": 0, "maximum": 1}

REFINEMENT_COMPARISON_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "before_scores", "after_scores", "improved", "summary",
    ],
    "properties": {
        "before_scores": {
            "type": "object",
            "additionalProperties": False,
            "required": list(REFINEMENT_CATEGORIES),
            "properties": {name: _SCORE for name in REFINEMENT_CATEGORIES},
        },
        "after_scores": {
            "type": "object",
            "additionalProperties": False,
            "required": list(REFINEMENT_CATEGORIES),
            "properties": {name: _SCORE for name in REFINEMENT_CATEGORIES},
        },
        "improved": {"type": "boolean"},
        "summary": {"type": "string", "maxLength": 800},
        "regressions": {
            "type": "array", "maxItems": 10, "items": {"type": "string"},
        },
    },
}

_INSTRUCTIONS = (
    "Image 1 is BEFORE refinement and image 2 is AFTER refinement of the same "
    "object. Score each category from 0 to 1 for BOTH images.\n"
    "primitive_appearance: 1 means the object does NOT look like assembled "
    "primitives (spheres, cylinders, boxes); 0 means it clearly does.\n"
    "form_integration: how much the parts read as one designed object.\n"
    "silhouette_quality: how readable and intentional the outline is.\n"
    "transition_quality: how well parts join rather than intersect abruptly.\n"
    "detail_distribution: whether detail is placed purposefully, not uniformly.\n"
    "focal_hierarchy: whether the eye is led to a main feature.\n"
    "surface_coherence: whether surfaces feel like one material language.\n"
    "mechanical_readability: for machines, how legible the mechanism is "
    "(score 0.5 if not applicable).\n"
    "organic_continuity: for creatures, how continuous the body flow is "
    "(score 0.5 if not applicable).\n"
    "architectural_depth: for buildings, how much structural depth reads "
    "(score 0.5 if not applicable).\n"
    "Set improved=true only if the after image is genuinely better overall. "
    "List any categories that got worse in regressions. "
    "Report visible evidence only."
)


@dataclass(frozen=True, slots=True)
class RefinementComparison:
    subject: str
    before_scores: dict[str, float]
    after_scores: dict[str, float]
    improved: bool
    summary: str
    regressions: tuple[str, ...] = ()
    model: str = ""

    @property
    def deltas(self) -> dict[str, float]:
        return {
            name: round(
                self.after_scores.get(name, 0.0)
                - self.before_scores.get(name, 0.0), 4
            )
            for name in REFINEMENT_CATEGORIES
        }

    @property
    def before_mean(self) -> float:
        values = [self.before_scores.get(n, 0.0) for n in REFINEMENT_CATEGORIES]
        return round(sum(values) / len(values), 4)

    @property
    def after_mean(self) -> float:
        values = [self.after_scores.get(n, 0.0) for n in REFINEMENT_CATEGORIES]
        return round(sum(values) / len(values), 4)


def decode_refinement_comparison(
    payload: dict, *, subject: str, model: str,
) -> RefinementComparison:
    """Validate a raw model response without rewriting any score."""
    for field in ("before_scores", "after_scores"):
        scores = payload.get(field)
        if not isinstance(scores, dict):
            raise ValueError(f"{field} must be an object")
        missing = set(REFINEMENT_CATEGORIES) - set(scores)
        if missing:
            raise ValueError(f"{field} missing categories: {sorted(missing)}")
        for name, value in scores.items():
            if name not in REFINEMENT_CATEGORIES:
                raise ValueError(f"unexpected category: {name}")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{field}.{name} must be a number")
            if not 0 <= float(value) <= 1:
                raise ValueError(f"{field}.{name} must be between 0 and 1")
    return RefinementComparison(
        subject=subject,
        before_scores={
            name: float(payload["before_scores"][name])
            for name in REFINEMENT_CATEGORIES
        },
        after_scores={
            name: float(payload["after_scores"][name])
            for name in REFINEMENT_CATEGORIES
        },
        improved=bool(payload.get("improved", False)),
        summary=str(payload.get("summary", ""))[:800],
        regressions=tuple(
            str(item) for item in payload.get("regressions", [])
        )[:10],
        model=model,
    )


def build_refinement_payload(
    before_path: str | Path, after_path: str | Path, *, model: str,
    subject: str, context: dict | None = None,
) -> dict:
    """Build the read-only Ollama request for a refinement comparison."""
    paths = [Path(before_path).resolve(), Path(after_path).resolve()]
    for path in paths:
        if path.suffix.lower() != ".png" or not path.is_file():
            raise ValueError("Comparison inputs must be existing PNG files")
    images = [
        base64.b64encode(path.read_bytes()).decode("ascii") for path in paths
    ]
    return {
        "model": model, "stream": False, "keep_alive": "30m",
        "format": REFINEMENT_COMPARISON_SCHEMA,
        "messages": [{
            "role": "user", "images": images,
            "content": (
                f"{SYSTEM_PROMPT}\nSubject: {subject}\n{_INSTRUCTIONS}\n"
                f"Trusted context: {json.dumps(context or {}, ensure_ascii=False)}"
            ),
        }],
    }
