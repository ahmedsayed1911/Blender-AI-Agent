"""Hash-bound local checkpoints for expensive read-only vision inference."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from .schema import decode_visual_critique

VISION_PROMPT_SCHEMA_VERSION = "creature-critique-v2"


def stable_hash(value: Any) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def file_hash(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@dataclass(frozen=True, slots=True)
class VisionCheckpoint:
    run_id: str
    project_id: str
    source_artifact: str
    image_sha256: str
    model_name: str
    prompt_schema_version: str
    blueprint_sha256: str
    ownership_sha256: str
    critique: dict[str, Any]
    deterministic_evidence: dict[str, Any]
    repair_plan_draft: dict[str, Any] | None
    created_at: str
    updated_at: str

    def validate(
        self, *, image_path: str | Path, model_name: str,
        blueprint: Any, ownership: Any,
        prompt_schema_version: str = VISION_PROMPT_SCHEMA_VERSION,
    ) -> None:
        checks = {
            "image hash": self.image_sha256 == file_hash(image_path),
            "model": self.model_name == model_name,
            "prompt/schema version":
                self.prompt_schema_version == prompt_schema_version,
            "blueprint": self.blueprint_sha256 == stable_hash(blueprint),
            "ownership": self.ownership_sha256 == stable_hash(ownership),
        }
        failed = [name for name, valid in checks.items() if not valid]
        if failed:
            raise ValueError("Checkpoint mismatch: " + ", ".join(failed))
        decode_visual_critique(self.critique)

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: str | Path) -> "VisionCheckpoint":
        return cls(**json.loads(Path(path).read_text(encoding="utf-8")))

    @classmethod
    def create(
        cls, *, run_id: str, source_artifact: str | Path, model_name: str,
        blueprint: Any, ownership: Any, critique: dict[str, Any],
        deterministic_evidence: dict[str, Any],
        repair_plan_draft: dict[str, Any] | None = None,
    ) -> "VisionCheckpoint":
        now = datetime.now(timezone.utc).isoformat()
        return cls(
            run_id, "local-blender-ai-agent", str(source_artifact),
            file_hash(source_artifact), model_name, VISION_PROMPT_SCHEMA_VERSION,
            stable_hash(blueprint), stable_hash(ownership), critique,
            deterministic_evidence, repair_plan_draft, now, now,
        )
