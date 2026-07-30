from pathlib import Path

import pytest

from tests.unit.test_vision_engine import payload
from vision_engine.checkpoint import VisionCheckpoint


def test_checkpoint_reuse_and_identity_rejection():
    image = Path("artifacts/checkpoint-test-before.png")
    image.write_bytes(b"\x89PNG\r\n\x1a\nstable")
    checkpoint = VisionCheckpoint.create(
        run_id="run", source_artifact=image, model_name="qwen3-vl:32b",
        blueprint={"nodes": ["jaw"]}, ownership={"Jaw": "MESH"},
        critique=payload(), deterministic_evidence={"score": 80},
    )
    try:
        checkpoint.validate(
            image_path=image, model_name="qwen3-vl:32b",
            blueprint={"nodes": ["jaw"]}, ownership={"Jaw": "MESH"},
        )
        with pytest.raises(ValueError, match="model"):
            checkpoint.validate(
                image_path=image, model_name="other",
                blueprint={"nodes": ["jaw"]}, ownership={"Jaw": "MESH"},
            )
        image.write_bytes(b"changed")
        with pytest.raises(ValueError, match="image hash"):
            checkpoint.validate(
                image_path=image, model_name="qwen3-vl:32b",
                blueprint={"nodes": ["jaw"]}, ownership={"Jaw": "MESH"},
            )
    finally:
        image.unlink(missing_ok=True)
