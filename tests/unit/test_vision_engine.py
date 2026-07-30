import json
import asyncio
from pathlib import Path

import httpx
import pytest

from vision_engine import VisionClient, compare_critiques, decode_visual_critique
from core.design_models import DesignPlan, DesignStep
from vision_engine.models import EvidenceState
from vision_engine.repairs import (
    BoundedVisionLoop, RepairRequest, reconcile_evidence,
    validate_repair_plan,
)
from vision_engine.preflight import preflight_repair_plan


def payload(score=75):
    category = {"score": score, "issues": []}
    return {
        "overall_score": score,
        **{name: category for name in (
            "subject_visibility", "camera_framing", "composition", "lighting",
            "proportions", "silhouette_readability",
            "component_connectivity", "floating_components",
            "component_visibility",
        )},
        "empty_frame_percentage": 40,
        "subject_coverage_percentage": 60,
        "issues": [{"description": "jaw gap", "category": "connectivity",
                    "confidence": .9}],
        "repair_recommendations": ["integrate jaw"],
        "confidence": .85,
        "summary": "Readable subject.",
    }


def test_strict_critique_and_comparison():
    before = decode_visual_critique(payload(70))
    after = decode_visual_critique(payload(75))
    assert compare_critiques(before, after, 3).improved
    bad = payload()
    bad["extra"] = True
    with pytest.raises(ValueError):
        decode_visual_critique(bad)


def test_loop_bounds():
    assert BoundedVisionLoop().maximum_iterations == 2
    with pytest.raises(ValueError):
        BoundedVisionLoop(3)


def test_mock_vision_client():
    image = Path("artifacts/mock-vision-preview.png")
    image.write_bytes(b"\x89PNG\r\n\x1a\nmock")

    def handler(request):
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "test"})
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3-vl:32b"}]})
        return httpx.Response(
            200, json={"message": {"content": json.dumps(payload())}}
        )

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), base_url="http://test"
        ) as http:
            client = VisionClient(base_url="http://test", http=http)
            await client.verify()
            result = await client.critique(image, "test subject")
            assert result.overall_score == 75
    try:
        asyncio.run(exercise())
    finally:
        image.unlink(missing_ok=True)


def test_evidence_reconciliation_and_stop_policy():
    critique = decode_visual_critique(payload())
    reconciled = reconcile_evidence(
        critique, confirmed_terms=("jaw",), conflicting_terms=("floating",)
    )
    assert reconciled[0].evidence_state is EvidenceState.CONFIRMED_BY_BOTH
    loop = BoundedVisionLoop(maximum_iterations=2, improvement_threshold=3)
    assert loop.stop_reason(70, 74, 1, 2) == "improvement_threshold_met"
    assert loop.stop_reason(70, 69, 1, 2) == "score_regressed"
    assert loop.stop_reason(70, 71, 1, 2) == "improvement_below_threshold"


def test_repair_ownership_and_step_limit():
    schema = {
        "type": "object", "required": ["object_name", "scale"],
        "additionalProperties": False,
        "properties": {
            "object_name": {"type": "string"},
            "scale": {"type": "array", "minItems": 3, "maxItems": 3,
                      "items": {"type": "number"}},
        },
    }
    tools = [{"name": "transform_object", "inputSchema": schema,
              "metadata": {"permission_level": "write",
                           "mutates_scene": True,
                           "requires_confirmation": True}}]
    critique = decode_visual_critique(payload())
    request = RepairRequest(critique, ("Owned",), "Camera", 1)
    plan = DesignPlan("repair", "repair", [
        DesignStep("s1", "transform_object",
                   {"object_name": "Other", "scale": [1, 1, 1]},
                   "invalid target")
    ])
    with pytest.raises(ValueError, match="unowned"):
        validate_repair_plan(plan, request, tools)
    plan.steps.append(DesignStep(
        "s2", "transform_object",
        {"object_name": "Owned", "scale": [1, 1, 1]}, "too many"
    ))
    with pytest.raises(ValueError, match="bounded"):
        validate_repair_plan(plan, request, tools)


def test_preflight_reproduces_object_name_only_failure_and_accepts_scale():
    schema = {
        "type": "object", "required": ["object_name"],
        "additionalProperties": False,
        "anyOf": [{"required": ["location"]},
                  {"required": ["rotation_degrees"]},
                  {"required": ["scale"]}],
        "properties": {
            "object_name": {"type": "string"},
            "location": {"type": "array"},
            "rotation_degrees": {"type": "array"},
            "scale": {"type": "array"},
        },
    }
    tools = [{"name": "transform_object", "inputSchema": schema,
              "metadata": {"permission_level": "write",
                           "mutates_scene": True,
                           "requires_confirmation": True}}]
    request = RepairRequest(
        decode_visual_critique(payload()), ("Owned",), "Camera", 5
    )
    invalid = DesignPlan("bad", "bad", [
        DesignStep("S1", "transform_object", {"object_name": "Owned"},
                   "previous exact failure")
    ])
    result = preflight_repair_plan(
        invalid, request, tools,
        {"objects": [{"name": "Owned", "type": "MESH"}]},
    )
    assert not result.valid
    assert "not valid under any" in result.rejected_steps[0].error
    valid = DesignPlan("good", "good", [
        DesignStep("S1", "transform_object",
                   {"object_name": "Owned", "scale": [1, 1, .9]},
                   "valid scale")
    ])
    assert preflight_repair_plan(
        valid, request, tools,
        {"objects": [{"name": "Owned", "type": "MESH"}]},
    ).valid
