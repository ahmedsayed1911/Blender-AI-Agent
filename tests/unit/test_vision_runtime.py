from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image

from core.config import RuntimeConfig
from vision_engine.image_comparison import compare_images
from vision_engine.runtime import VisionInvocationRecord, route_model


def test_model_roles_and_backward_compatible_fallback(monkeypatch):
    monkeypatch.setenv("BAA_VISION_MODEL", "legacy:32b")
    config = RuntimeConfig.from_env()
    assert config.vision_critic_model == ""
    route = route_model(config, "critic", {"legacy:32b"})
    assert route.model == "legacy:32b"
    configured = replace(
        config, vision_critic_model="fast:8b",
        vision_comparator_model="fast:8b", vision_quality_mode="fast",
    )
    assert route_model(
        configured, "comparator", {"fast:8b", "legacy:32b"}
    ).model == "fast:8b"


def test_balanced_confidence_escalation_and_quality_routing():
    config = replace(
        RuntimeConfig(), vision_critic_model="fast:8b",
        vision_final_audit_model="quality:32b",
        vision_quality_mode="balanced",
    )
    route = route_model(
        config, "critic", {"fast:8b", "quality:32b"},
        confidence=.4,
    )
    assert route.model == "fast:8b"
    assert route.fallback_model == "quality:32b"
    quality = replace(config, vision_quality_mode="quality")
    assert route_model(
        quality, "final_audit", {"quality:32b"}
    ).model == "quality:32b"


def test_invocation_artifact_and_deterministic_comparison():
    before = Path("artifacts/runtime-before.png")
    after = Path("artifacts/runtime-after.png")
    artifact_dir = Path("artifacts/runtime-test-invocations")
    Image.new("RGB", (8, 8), (20, 20, 20)).save(before)
    changed = Image.new("RGB", (8, 8), (20, 20, 20))
    changed.putpixel((4, 4), (250, 250, 250))
    changed.save(after)
    try:
        result = compare_images(before, after)
        assert result.before_sha256 != result.after_sha256
        assert result.changed_pixel_percentage > 0
        record = VisionInvocationRecord.start(
            run_id="run", iteration=1, role="comparator", model="fast",
            source_image_ids=[before.as_posix(), after.as_posix()],
            image_hashes=[result.before_sha256, result.after_sha256],
            prompt_version="p1", schema_version="s1",
        )
        record.finish(0, result={"visually_helped": False},
                      accepted_model="fast")
        path = record.save(artifact_dir)
        assert path.is_file()
        assert record.status == "completed"
        assert record.accepted_model == "fast"
    finally:
        before.unlink(missing_ok=True)
        after.unlink(missing_ok=True)
        for path in artifact_dir.glob("*.json"):
            path.unlink()
        artifact_dir.rmdir()
