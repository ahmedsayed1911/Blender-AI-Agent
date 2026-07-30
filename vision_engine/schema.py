"""Strict JSON schema and canonical decoding."""

from __future__ import annotations

from jsonschema import Draft202012Validator

from .models import (
    EvidenceState, VisualCategory, VisualCritique, VisualIssue,
    VisionBeforeAfter,
)

CATEGORY = {
    "type": "object", "additionalProperties": False,
    "required": ["score", "issues"],
    "properties": {
        "score": {"type": "number", "minimum": 0, "maximum": 100},
        "issues": {
            "type": "array", "maxItems": 8,
            "items": {"type": "string", "minLength": 1, "maxLength": 240},
        },
    },
}
CATEGORIES = (
    "subject_visibility", "camera_framing", "composition", "lighting",
    "proportions", "silhouette_readability", "component_connectivity",
    "floating_components", "component_visibility",
)
VISUAL_CRITIQUE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": [
        "overall_score", *CATEGORIES, "empty_frame_percentage",
        "subject_coverage_percentage", "issues", "repair_recommendations",
        "confidence", "summary",
    ],
    "properties": {
        "overall_score": {"type": "number", "minimum": 0, "maximum": 100},
        **{name: CATEGORY for name in CATEGORIES},
        "empty_frame_percentage": {
            "type": "number", "minimum": 0, "maximum": 100,
        },
        "subject_coverage_percentage": {
            "type": "number", "minimum": 0, "maximum": 100,
        },
        "issues": {
            "type": "array", "maxItems": 16,
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["description", "category", "confidence"],
                "properties": {
                    "description": {"type": "string", "minLength": 1},
                    "category": {"type": "string", "minLength": 1},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                },
            },
        },
        "repair_recommendations": {
            "type": "array", "maxItems": 8, "uniqueItems": True,
            "items": {"type": "string", "minLength": 1, "maxLength": 240},
        },
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "summary": {"type": "string", "minLength": 1, "maxLength": 1000},
    },
}


def decode_visual_critique(data: dict) -> VisualCritique:
    errors = list(Draft202012Validator(VISUAL_CRITIQUE_SCHEMA).iter_errors(data))
    if errors:
        raise ValueError(f"Invalid VisualCritique JSON: {errors[0].message}")
    categories = {
        name: VisualCategory(
            float(data[name]["score"]), tuple(data[name]["issues"])
        ) for name in CATEGORIES
    }
    return VisualCritique(
        float(data["overall_score"]), **categories,
        empty_frame_percentage=float(data["empty_frame_percentage"]),
        subject_coverage_percentage=float(data["subject_coverage_percentage"]),
        issues=tuple(VisualIssue(
            item["description"], item["category"], float(item["confidence"])
        ) for item in data["issues"]),
        repair_recommendations=tuple(data["repair_recommendations"]),
        confidence=float(data["confidence"]),
        summary=data["summary"],
    )


VISION_COMPARISON_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": [
        "before_score", "after_score", "score_delta", "improved_categories",
        "regressed_categories", "resolved_issues", "unresolved_issues",
        "new_issues", "visually_helped", "confidence",
    ],
    "properties": {
        **{key: {"type": "number", "minimum": 0, "maximum": 100}
           for key in ("before_score", "after_score")},
        "score_delta": {"type": "number", "minimum": -100, "maximum": 100},
        **{key: {"type": "array", "items": {"type": "string"}}
           for key in ("improved_categories", "regressed_categories",
                       "resolved_issues", "unresolved_issues", "new_issues")},
        "visually_helped": {"type": "boolean"},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
    },
}


def decode_visual_comparison(data: dict) -> VisionBeforeAfter:
    errors = list(Draft202012Validator(VISION_COMPARISON_SCHEMA).iter_errors(data))
    if errors:
        raise ValueError(f"Invalid visual comparison JSON: {errors[0].message}")
    return VisionBeforeAfter(
        float(data["before_score"]), float(data["after_score"]),
        float(data["score_delta"]), tuple(data["improved_categories"]),
        tuple(data["regressed_categories"]), tuple(data["resolved_issues"]),
        tuple(data["unresolved_issues"]), tuple(data["new_issues"]),
        bool(data["visually_helped"]),
        float(data["confidence"]),
    )
