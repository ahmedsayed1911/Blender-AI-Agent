"""Deterministic vision-role routing and web-ready invocation records."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any
import uuid

from core.config import RuntimeConfig


@dataclass(frozen=True, slots=True)
class VisionRoute:
    role: str
    model: str
    fallback_model: str | None
    timeout: float
    quality_mode: str


def route_model(
    config: RuntimeConfig, role: str, installed: set[str],
    *, confidence: float | None = None, disagreement: bool = False,
    previous_timeout: bool = False,
) -> VisionRoute:
    if config.vision_quality_mode not in {"fast", "balanced", "quality"}:
        raise ValueError("BAA_VISION_QUALITY_MODE must be fast, balanced, or quality")
    configured = {
        "critic": config.vision_critic_model,
        "comparator": config.vision_comparator_model,
        "final_audit": config.vision_final_audit_model,
    }.get(role)
    if configured is None:
        raise ValueError(f"Unknown vision role: {role}")
    primary = configured or config.vision_model
    if primary not in installed:
        raise ValueError(f"Configured {role} model is not installed: {primary}")
    fallback = None
    quality = config.vision_final_audit_model or config.vision_model
    needs_quality = (
        config.vision_quality_mode == "quality" and role == "final_audit"
        or config.vision_quality_mode == "balanced"
        and ((confidence is not None and confidence < .65) or disagreement)
    )
    if (previous_timeout or needs_quality) and quality in installed \
            and quality != primary:
        fallback = quality
    timeout = (
        config.vision_quality_timeout
        if primary == quality and role == "final_audit"
        else config.vision_fast_timeout
    )
    return VisionRoute(
        role, primary, fallback, timeout, config.vision_quality_mode
    )


@dataclass(slots=True)
class VisionInvocationRecord:
    invocation_id: str
    run_id: str
    iteration: int
    role: str
    model: str
    source_image_ids: list[str]
    image_hashes: list[str]
    prompt_version: str
    schema_version: str
    status: str
    started_at: str
    completed_at: str | None = None
    duration: float | None = None
    queue_wait: float = 0.0
    model_load_duration: float | None = None
    prompt_eval_duration: float | None = None
    generation_duration: float | None = None
    parsing_duration: float | None = None
    result: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    fallback_model: str | None = None
    accepted_model: str | None = None

    @classmethod
    def start(cls, **kwargs) -> "VisionInvocationRecord":
        return cls(
            invocation_id=str(uuid.uuid4()),
            started_at=datetime.now(timezone.utc).isoformat(),
            status="processing", **kwargs,
        )

    def finish(
        self, started: float, *, result: dict[str, Any] | None = None,
        error: dict[str, Any] | None = None, accepted_model: str | None = None,
    ) -> None:
        self.duration = time.monotonic() - started
        self.completed_at = datetime.now(timezone.utc).isoformat()
        self.result, self.error = result, error
        self.accepted_model = accepted_model
        self.status = "completed" if result is not None else "timed_out" \
            if error and "TIMEOUT" in str(error).upper() else "failed"

    def save(self, directory: str | Path) -> Path:
        target = Path(directory) / f"{self.invocation_id}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return target
