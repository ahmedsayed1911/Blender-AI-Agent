"""Strict generation-intent parsing and deterministic classification."""

from __future__ import annotations

import json

from .domains import SUPPORTED_CATEGORIES
from .models import GenerationDomain, GenerationIntent

__all__ = [
    "classify_request", "parse_generation_intent", "resolve_generation_target",
]


def classify_request(text: str) -> tuple[GenerationDomain, str]:
    lowered = text.lower()
    if any(word in lowered for word in (
        "creature", "monster", "lizard", "dragon", "wyvern", "spider",
        "arachnid", "serpent", "snake", "beast", "golem", "ogre",
    )):
        return GenerationDomain.STYLIZED_CREATURE, "quadruped_creature"
    if "lamp" in lowered:
        return GenerationDomain.HARD_SURFACE_PRODUCT, "desk_lamp"
    if "bottle" in lowered:
        return GenerationDomain.HARD_SURFACE_PRODUCT, "bottle"
    if "speaker" in lowered:
        return GenerationDomain.HARD_SURFACE_PRODUCT, "speaker"
    if "crate" in lowered:
        return GenerationDomain.HARD_SURFACE_PRODUCT, "storage_crate"
    if any(word in lowered for word in (
        "room", "office", "bedroom", "coffee shop", "living",
    )):
        category = "office" if "office" in lowered else (
            "bedroom" if "bedroom" in lowered else (
                "coffee_shop" if "coffee shop" in lowered else "living_room"
            )
        )
        return GenerationDomain.INTERIOR_ENVIRONMENT, category
    raise ValueError("Unable to classify request into a supported domain")


def resolve_generation_target(text: str) -> tuple[GenerationDomain, str]:
    """Classify a prompt, falling back to general composition.

    The legacy classifier keeps first refusal so every previously supported
    prompt behaves exactly as before; anything it cannot place becomes a
    general object whose category is its semantic family.
    """
    try:
        return classify_request(text)
    except ValueError:
        from general_3d_engine.recipes import classify_family

        return GenerationDomain.GENERAL_OBJECT, classify_family(text).value


def parse_generation_intent(
    raw_request: str, payload: str | dict | None = None, *,
    allow_classification_correction: bool = False,
    allow_general_fallback: bool = False,
) -> GenerationIntent:
    deterministic_domain, deterministic_category = (
        resolve_generation_target(raw_request) if allow_general_fallback
        else classify_request(raw_request)
    )
    if payload is None:
        data = {}
    elif isinstance(payload, str):
        try:
            data = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Malformed GenerationIntent JSON: {exc}") from exc
    elif isinstance(payload, dict):
        data = payload
    else:
        raise TypeError("GenerationIntent payload must be JSON text or mapping")
    allowed = {
        "raw_request", "domain", "category", "subtype", "style", "purpose",
        "target_scale", "requested_features", "materials", "colors",
        "symmetry", "pose", "detail_level", "render_intent", "exclusions",
        "assumptions",
    }
    unknown = set(data) - allowed
    if unknown:
        raise ValueError(
            "Unknown GenerationIntent fields: " + ", ".join(sorted(unknown))
        )
    domain = GenerationDomain(data.get("domain", deterministic_domain.value))
    category = str(data.get("category", deterministic_category))
    category = {
        "lamp": "desk_lamp",
        "desk lamp": "desk_lamp",
        "quadruped": "quadruped_creature",
        "creature": "quadruped_creature",
    }.get(category.lower(), category)
    corrected = domain != deterministic_domain or category != deterministic_category
    if corrected and not allow_classification_correction:
        raise ValueError(
            "Qwen classification conflicts with deterministic domain policy: "
            f"received {domain.value}/{category}, expected "
            f"{deterministic_domain.value}/{deterministic_category}"
        )
    if corrected:
        domain, category = deterministic_domain, deterministic_category
    if category not in SUPPORTED_CATEGORIES[domain]:
        raise ValueError(f"Unsupported category: {domain.value}/{category}")
    defaults = {
        GenerationDomain.HARD_SURFACE_PRODUCT: (
            "modern", (.9, .55, 1.35), "none",
        ),
        GenerationDomain.STYLIZED_CREATURE: (
            "dark_fantasy_blockout", (3.8, 1.25, 2.6), "bilateral_x",
        ),
        GenerationDomain.INTERIOR_ENVIRONMENT: (
            "modern", (6, 5, 2.7), "none",
        ),
        GenerationDomain.GENERAL_OBJECT: (
            "general", (2.0, 2.0, 2.0), "bilateral_x",
        ),
    }
    default_style, default_scale, default_symmetry = defaults[domain]
    subtype, subtype_corrected = _resolve_subtype(
        domain, category, raw_request, data.get("subtype"),
        allow_classification_correction,
    )
    return GenerationIntent(
        raw_request, domain, category, subtype,
        str(data.get("style", default_style)),
        str(data.get("purpose", "safe procedural preview")),
        tuple(data.get("target_scale", default_scale)),
        tuple(data.get("requested_features", ())),
        tuple(data.get("materials", ())), tuple(data.get("colors", ())),
        str(data.get("symmetry", default_symmetry)),
        str(data.get("pose", "neutral")),
        str(data.get("detail_level", "medium")),
        str(data.get("render_intent", "preview")),
        tuple(data.get("exclusions", ())),
        tuple(data.get("assumptions", (
            "Classification was deterministically validated.",
        ))) + (
            ("Qwen classification was corrected by deterministic policy.",)
            if corrected else ()
        ) + (
            ("Qwen anatomy archetype was corrected by deterministic policy.",)
            if subtype_corrected else ()
        ),
    )


def _resolve_subtype(
    domain: GenerationDomain, category: str, raw_request: str,
    requested_subtype, allow_classification_correction: bool,
) -> tuple[str, bool]:
    """Creature domain: subtype selects the anatomy archetype, resolved with
    the same deterministic-policy-wins pattern used for domain/category.
    Other domains: subtype defaults to category, unchanged behavior."""
    if domain is not GenerationDomain.STYLIZED_CREATURE:
        return str(requested_subtype) if requested_subtype is not None else category, False
    from anatomy_engine import AnatomyArchetype, classify_archetype

    deterministic = classify_archetype(raw_request).value
    valid = {item.value for item in AnatomyArchetype}
    if requested_subtype is None or str(requested_subtype) not in valid:
        return deterministic, False
    if str(requested_subtype) == deterministic:
        return deterministic, False
    if not allow_classification_correction:
        raise ValueError(
            "Qwen anatomy archetype conflicts with deterministic policy: "
            f"received {requested_subtype}, expected {deterministic}"
        )
    return deterministic, True
