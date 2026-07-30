"""Semantic material roles with controlled PBR parameters.

Roles are allowlisted and map to fixed base colour / roughness / metallic
triples. No external textures, no shader graphs, no downloaded assets.
"""

from __future__ import annotations

# role -> (base_color RGBA, roughness, metallic)
MATERIAL_LIBRARY: dict[str, tuple[list[float], float, float]] = {
    "steel": ([.62, .65, .70, 1], .18, .95),
    "metal": ([.34, .36, .40, 1], .32, .88),
    "painted_metal": ([.20, .26, .34, 1], .42, .55),
    "dark_mechanical": ([.07, .08, .09, 1], .55, .72),
    "leather": ([.16, .09, .05, 1], .78, .02),
    "dark_wood": ([.13, .08, .05, 1], .74, .02),
    "stone": ([.26, .25, .23, 1], .86, .02),
    "darker_stone": ([.14, .14, .13, 1], .88, .02),
    "roof_material": ([.17, .07, .07, 1], .70, .05),
    # Architectural roles: restrained, desaturated, fully rough. Slate is a
    # cool grey-blue, not the pink plastic the previous roof read as.
    "primary_stone": ([.30, .29, .27, 1], .92, .0),
    "secondary_stone": ([.21, .20, .19, 1], .95, .0),
    "roof": ([.13, .14, .16, 1], .80, .02),
    "metal_detail": ([.17, .17, .18, 1], .48, .70),
    "wood": ([.11, .07, .04, 1], .80, .0),
    "emissive_window": ([1, .74, .38, 1], .35, .0),
    "ground": ([.19, .18, .16, 1], .96, .0),
    "glass": ([.05, .08, .12, 1], .12, .30),
    "emissive": ([1, .55, .18, 1], .20, .05),
    "fabric": ([.28, .18, .22, 1], .90, .01),
}

DEFAULT_ROLE = "metal"

# Deterministic fallbacks so an unknown role never reaches Blender.
ROLE_ALIASES = {
    "iron": "metal", "silver": "metal", "chrome": "metal",
    "blade_metal": "steel", "steel_metal": "steel",
    "armor": "painted_metal", "plating": "painted_metal",
    "joint": "dark_mechanical", "mechanical": "dark_mechanical",
    "rubber": "dark_mechanical",
    "wood": "dark_wood", "timber": "dark_wood",
    "brick": "primary_stone", "masonry": "primary_stone",
    "concrete": "primary_stone", "slate": "roof",
    "roof_material": "roof", "darker_stone": "secondary_stone",
    "window": "glass", "cockpit": "glass", "canopy": "glass",
    "light": "emissive", "glow": "emissive", "eyes": "emissive",
    "cloth": "fabric", "grip": "leather", "hide": "leather",
}


def resolve_material_role(role: str) -> str:
    """Map a proposed role onto the allowlisted library, never failing open."""
    candidate = (role or "").strip().lower().replace(" ", "_")
    if candidate in MATERIAL_LIBRARY:
        return candidate
    if candidate in ROLE_ALIASES:
        return ROLE_ALIASES[candidate]
    return DEFAULT_ROLE


def material_parameters(role: str) -> tuple[list[float], float, float]:
    return MATERIAL_LIBRARY[resolve_material_role(role)]


def material_object_name(role: str, token: str) -> str:
    resolved = resolve_material_role(role)
    stem = "".join(part.title() for part in resolved.split("_"))
    return f"Gen{stem}_{token}"[:63]
