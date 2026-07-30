"""Supported domain/category policy."""

from .models import GenerationDomain

SUPPORTED_CATEGORIES = {
    GenerationDomain.INTERIOR_ENVIRONMENT: {
        "living_room", "bedroom", "office", "coffee_shop",
    },
    GenerationDomain.HARD_SURFACE_PRODUCT: {
        "desk_lamp", "bottle", "speaker", "storage_crate",
    },
    GenerationDomain.STYLIZED_CREATURE: {"quadruped_creature"},
    # General composition: the category is the semantic object family, which
    # is fixed by the ObjectFamily allowlist rather than a per-noun list.
    GenerationDomain.GENERAL_OBJECT: {
        "bladed_tool", "mechanical_figure", "vehicle", "architecture",
        "creature", "product", "container",
    },
}

SUPPORTED_STRATEGIES = {"cube", "sphere", "cylinder", "tapered_segment"}
SUPPORTED_SYMMETRY = {"none", "bilateral_x"}
