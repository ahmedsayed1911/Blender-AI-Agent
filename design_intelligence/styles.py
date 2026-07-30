"""Validated built-in style profiles; never model-generated style code."""

from __future__ import annotations

from .models import ColorPalette, STYLES, StyleProfile

_COMMON = {
    "floor": (0.35, 0.25, 0.16, 1.0),
    "wall": (0.82, 0.80, 0.74, 1.0),
    "primary_furniture": (0.22, 0.38, 0.42, 1.0),
    "secondary_furniture": (0.58, 0.48, 0.36, 1.0),
    "wood": (0.36, 0.18, 0.07, 1.0),
    "metal": (0.12, 0.13, 0.15, 1.0),
    "fabric": (0.34, 0.48, 0.50, 1.0),
    "accent": (0.72, 0.32, 0.18, 1.0),
    "light_warm": (1.0, 0.76, 0.52, 1.0),
    "light_cool": (0.65, 0.78, 1.0, 1.0),
}


def _profile(name, overrides, shape, lighting, spacing):
    colors = {**_COMMON, **overrides}
    return StyleProfile(
        name, ColorPalette(colors),
        ("controlled Principled materials", "shared semantic material roles"),
        shape, lighting, ("open-side three-quarter view", "frame primary subjects"),
        spacing,
        {
            "living_room": ("sofa", "coffee_table", "rug", "side_table"),
            "bedroom": ("bed", "nightstand"),
            "office": ("desk", "chair", "bookshelf"),
            "coffee_shop": ("counter", "cafe_table", "chair"),
        },
    )


STYLE_PROFILES = {
    "modern": _profile("modern", {}, ("clean", "moderately beveled"),
                       ("balanced warm key", "controlled fill"), .8),
    "scandinavian": _profile(
        "scandinavian",
        {"floor": (.62, .46, .29, 1), "wall": (.93, .91, .84, 1),
         "fabric": (.44, .65, .68, 1), "accent": (.74, .48, .30, 1)},
        ("simple rounded", "light proportions"),
        ("large soft warm key", "gentle fill", "low-energy rim"), .9,
    ),
    "industrial": _profile(
        "industrial",
        {"floor": (.13, .13, .14, 1), "wall": (.30, .29, .27, 1),
         "metal": (.08, .09, .10, 1), "wood": (.28, .12, .04, 1)},
        ("heavier", "structural"), ("directional key", "low fill"), .8,
    ),
    "minimalist": _profile(
        "minimalist",
        {"floor": (.70, .68, .62, 1), "wall": (.94, .94, .91, 1),
         "primary_furniture": (.22, .23, .24, 1), "accent": (.20, .42, .52, 1)},
        ("simple", "restrained"), ("broad soft key", "minimal fill"), 1.0,
    ),
}


def resolve_style(name: str) -> StyleProfile:
    if name not in STYLES:
        raise ValueError(f"Unsupported style: {name}")
    return STYLE_PROFILES[name]
