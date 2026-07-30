"""Declarative object recipes.

A recipe is data: an ordered list of bounded pattern requests. There is no
SwordGenerator, RobotGenerator, or SpaceshipGenerator -- every object below
is assembled by the same :func:`general_3d_engine.builder.build_object`
walking these pattern lists. Adding an object kind means adding data here (or
letting the planner propose it), never a new code path.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .grammar import PatternRequest
from .models import AttachmentKind, GeometryHint, ObjectFamily

Vector3 = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class ObjectRecipe:
    family: ObjectFamily
    overall_dimensions: Vector3
    root: PatternRequest
    parts: tuple[PatternRequest, ...]
    keywords: tuple[str, ...] = ()


def _p(pattern, role, parent, material, size, **kwargs) -> PatternRequest:
    return PatternRequest(
        pattern=pattern, role=role, parent_id=parent, material_role=material,
        size=size, **kwargs,
    )


BLADED_TOOL = ObjectRecipe(
    family=ObjectFamily.BLADED_TOOL,
    overall_dimensions=(0.24, 0.24, 1.15),
    root=_p("axial_body", "grip", None, "leather", (.05, .05, .22),
            geometry_hint=GeometryHint.CYLINDER),
    parts=(
        _p("single", "pommel", "grip", "metal", (.075, .075, .075),
           offset=(0, 0, -.145), geometry_hint=GeometryHint.SPHERE,
           attachment=AttachmentKind.BOTTOM),
        # Wider guard and a longer blade give a longsword its proportions
        # without adding objects.
        _p("single", "guard", "grip", "metal", (.05, .42, .055),
           offset=(0, 0, .13), geometry_hint=GeometryHint.BOX,
           attachment=AttachmentKind.TOP),
        _p("single", "blade", "guard", "steel", (.042, .115, .95),
           offset=(0, 0, .52), geometry_hint=GeometryHint.BLADE,
           attachment=AttachmentKind.TOP, tags=("silhouette",)),
    ),
    # Object nouns only. Part names like "blade" are deliberately excluded:
    # they appear in unrelated prompts ("a windmill with four blades").
    keywords=("sword", "longsword", "dagger", "katana", "machete", "rapier"),
)

MECHANICAL_FIGURE = ObjectRecipe(
    family=ObjectFamily.MECHANICAL_FIGURE,
    overall_dimensions=(1.5, .9, 2.3),
    root=_p("axial_body", "torso", None, "painted_metal", (.62, .46, .78),
            offset=(0, 0, 1.32), geometry_hint=GeometryHint.BOX),
    parts=(
        _p("single", "pelvis", "torso", "dark_mechanical", (.5, .4, .26),
           offset=(0, 0, .92), geometry_hint=GeometryHint.BOX,
           attachment=AttachmentKind.BOTTOM),
        _p("single", "neck", "torso", "dark_mechanical", (.16, .16, .12),
           offset=(0, 0, 1.78), geometry_hint=GeometryHint.CYLINDER,
           attachment=AttachmentKind.TOP),
        _p("single", "head", "neck", "painted_metal", (.34, .32, .32),
           offset=(0, 0, 2.0), geometry_hint=GeometryHint.BOX,
           attachment=AttachmentKind.TOP),
        _p("bilateral_appendages", "eye", "head", "emissive", (.07, .05, .07),
           offset=(.14, 0, 2.03), spread=.09, count=2,
           geometry_hint=GeometryHint.SPHERE),
        _p("bilateral_appendages", "shoulder_armor", "torso", "painted_metal",
           (.26, .22, .24), offset=(0, 0, 1.62), spread=.42, count=2,
           geometry_hint=GeometryHint.SHELL, tags=("silhouette",)),
        _p("bilateral_appendages", "shoulder_joint", "torso",
           "dark_mechanical", (.14, .14, .14), offset=(0, 0, 1.52),
           spread=.4, count=2, geometry_hint=GeometryHint.SPHERE,
           tags=("joint",)),
        _p("bilateral_appendages", "upper_arm", "torso", "painted_metal",
           (.15, .15, .44), offset=(0, 0, 1.24), spread=.4, count=2,
           geometry_hint=GeometryHint.TAPERED),
        _p("bilateral_appendages", "elbow_joint", "torso", "dark_mechanical",
           (.12, .12, .12), offset=(0, 0, 1.0), spread=.4, count=2,
           geometry_hint=GeometryHint.SPHERE, tags=("joint",)),
        _p("bilateral_appendages", "forearm", "torso", "painted_metal",
           (.13, .13, .4), offset=(0, 0, .78), spread=.4, count=2,
           geometry_hint=GeometryHint.TAPERED),
        _p("bilateral_appendages", "hip_joint", "pelvis", "dark_mechanical",
           (.14, .14, .14), offset=(0, 0, .84), spread=.2, count=2,
           geometry_hint=GeometryHint.SPHERE, tags=("joint",)),
        _p("bilateral_appendages", "thigh", "pelvis", "painted_metal",
           (.19, .19, .46), offset=(0, 0, .56), spread=.2, count=2,
           geometry_hint=GeometryHint.TAPERED),
        _p("bilateral_appendages", "knee_joint", "pelvis", "dark_mechanical",
           (.13, .13, .13), offset=(0, 0, .32), spread=.2, count=2,
           geometry_hint=GeometryHint.SPHERE, tags=("joint",)),
        _p("bilateral_appendages", "shin", "pelvis", "painted_metal",
           (.16, .16, .30), offset=(0, 0, .22), spread=.2, count=2,
           geometry_hint=GeometryHint.TAPERED),
        _p("bilateral_appendages", "foot", "pelvis", "dark_mechanical",
           (.26, .2, .1), offset=(.04, 0, .05), spread=.2, count=2,
           geometry_hint=GeometryHint.BOX, grounded=True),
    ),
    keywords=("robot", "mech", "android", "droid", "automaton"),
)

VEHICLE = ObjectRecipe(
    family=ObjectFamily.VEHICLE,
    overall_dimensions=(3.0, 2.6, .9),
    root=_p("axial_body", "hull", None, "metal", (1.5, .46, .38),
            offset=(0, 0, .62), geometry_hint=GeometryHint.TAPERED),
    parts=(
        _p("single", "cockpit", "hull", "glass", (.42, .34, .24),
           offset=(.52, 0, .86), geometry_hint=GeometryHint.SHELL,
           attachment=AttachmentKind.TOP, tags=("silhouette",)),
        _p("single", "nose", "hull", "metal", (.44, .26, .22),
           offset=(1.18, 0, .6), geometry_hint=GeometryHint.CONE,
           attachment=AttachmentKind.FRONT),
        # A root fairing carries the wing into the hull instead of butting.
        _p("bilateral_appendages", "wing_root", "hull", "metal",
           (.42, .3, .16), offset=(-.1, 0, .6), spread=.3, count=2,
           geometry_hint=GeometryHint.TAPERED),
        _p("bilateral_appendages", "wing", "hull", "metal", (.86, .62, .08),
           offset=(-.12, 0, .6), spread=.72, count=2,
           geometry_hint=GeometryHint.BLADE, tags=("silhouette",)),
        # Engines read as the rear focal mass: larger nacelles, a bright
        # nozzle, and a collar tying them to the hull.
        _p("bilateral_appendages", "engine", "hull", "dark_mechanical",
           (.62, .28, .28), offset=(-.84, 0, .58), spread=.46, count=2,
           geometry_hint=GeometryHint.CYLINDER, tags=("silhouette",)),
        _p("bilateral_appendages", "engine_collar", "hull", "metal",
           (.14, .32, .32), offset=(-.52, 0, .58), spread=.46, count=2,
           geometry_hint=GeometryHint.DISC),
        _p("bilateral_appendages", "thruster", "hull", "emissive",
           (.16, .22, .22), offset=(-1.22, 0, .58), spread=.46, count=2,
           geometry_hint=GeometryHint.DISC),
        # Gear reads as a strut plus a footpad rather than a bare peg.
        _p("bilateral_appendages", "landing_gear", "hull", "dark_mechanical",
           (.08, .08, .42), offset=(.2, 0, .27), spread=.2, count=2,
           geometry_hint=GeometryHint.CYLINDER),
        _p("bilateral_appendages", "gear_pad", "hull", "metal",
           (.17, .13, .06), offset=(.2, 0, .06), spread=.2, count=2,
           geometry_hint=GeometryHint.BOX, grounded=True),
        _p("single", "tail_fin", "hull", "metal", (.3, .06, .42),
           offset=(-1.0, 0, .92), geometry_hint=GeometryHint.BLADE,
           attachment=AttachmentKind.TOP),
    ),
    keywords=("spaceship", "starship", "starfighter", "shuttle", "gunship"),
)

ARCHITECTURE = ObjectRecipe(
    family=ObjectFamily.ARCHITECTURE,
    overall_dimensions=(4.4, 4.4, 6.2),
    # Stepped footing: courses narrowing upward read as deliberate masonry.
    root=_p("stepped_base", "foundation", None, "primary_stone",
            (3.2, 3.2, .22), offset=(0, 0, 0), count=3, taper=.9,
            geometry_hint=GeometryHint.BOX, grounded=True),
    parts=(
        # Curtain walls: battered, thick, with a capping course.
        _p("radial_appendages", "wall_section", "foundation_1",
           "primary_stone", (.52, 2.3, 1.5), offset=(0, 0, 1.45),
           spread=1.42, count=4, geometry_hint=GeometryHint.BOX,
           tags=("silhouette",)),
        # Parapet merlons; the gaps between them are the crenels.
        _p("battlement_ring", "merlon", "foundation_1", "secondary_stone",
           (.34, .34, .42), offset=(0, 0, 2.36), spread=1.5, count=10,
           geometry_hint=GeometryHint.BOX),
        # Corner towers, deliberately shorter than the keep.
        _p("radial_appendages", "corner_tower", "foundation_1",
           "primary_stone", (.86, .86, 2.6), offset=(0, 0, 1.62),
           spread=1.66, count=4, geometry_hint=GeometryHint.CYLINDER,
           tags=("silhouette",)),
        _p("battlement_ring", "corner_merlon", "foundation_1",
           "secondary_stone", (.2, .2, .3), offset=(0, 0, 3.05),
           spread=1.66, count=8, geometry_hint=GeometryHint.BOX),
        # Central keep: base, shaft and upper stage read as one tower.
        _p("stacked_sections", "keep", "foundation_1", "primary_stone",
           (1.5, 1.5, 1.35), offset=(0, 0, .66), count=3, taper=.92,
           geometry_hint=GeometryHint.CYLINDER, tags=("silhouette",)),
        _p("single", "keep_ledge", "keep_3", "secondary_stone",
           (1.62, 1.62, .2), offset=(0, 0, 4.62),
           geometry_hint=GeometryHint.BOX, attachment=AttachmentKind.TOP),
        _p("battlement_ring", "keep_merlon", "keep_ledge", "secondary_stone",
           (.24, .24, .34), offset=(0, 0, 4.9), spread=.72, count=8,
           geometry_hint=GeometryHint.BOX),
        # Spire with an eaves overhang so the roof reads as constructed.
        _p("single", "roof", "keep_ledge", "roof", (1.5, 1.5, 1.5),
           offset=(0, 0, 5.85), geometry_hint=GeometryHint.CONE,
           attachment=AttachmentKind.BOTTOM, tags=("silhouette",)),
        # Gatehouse: flanking piers plus a deep arched opening.
        _p("bilateral_appendages", "gate_pier", "foundation_1",
           "primary_stone", (.6, .5, 2.0), offset=(1.5, 0, 1.7),
           spread=.72, count=2, geometry_hint=GeometryHint.BOX,
           tags=("silhouette",)),
        _p("framed_opening", "gate", "foundation_1", "dark_wood",
           (.86, 1.3, .5), offset=(1.62, 0, 1.15),
           geometry_hint=GeometryHint.BOX, tags=("opening",)),
        _p("single", "gate_lintel_band", "foundation_1", "secondary_stone",
           (.34, 1.7, .22), offset=(1.6, 0, 2.12),
           geometry_hint=GeometryHint.BOX),
        # Arched windows on the keep shaft.
        _p("framed_opening", "window", "keep_2", "emissive_window",
           (.24, .42, .22), offset=(.78, 0, 2.7),
           geometry_hint=GeometryHint.BOX, tags=("opening",)),
    ),
    keywords=("castle", "keep", "fortress", "citadel", "watchtower",
              "lookout", "belfry", "minaret"),
)

WATCHTOWER = ObjectRecipe(
    family=ObjectFamily.ARCHITECTURE,
    overall_dimensions=(2.6, 2.6, 7.0),
    root=_p("stepped_base", "foundation", None, "primary_stone",
            (2.0, 2.0, .2), offset=(0, 0, 0), count=3, taper=.88,
            geometry_hint=GeometryHint.BOX, grounded=True),
    parts=(
        # Faceted shaft in three courses.
        _p("stacked_sections", "shaft", "foundation_1", "primary_stone",
           (1.15, 1.15, 1.6), offset=(0, 0, .6), count=3, taper=.93,
           geometry_hint=GeometryHint.CYLINDER, tags=("silhouette",)),
        # External ledges mark each storey.
        _p("single", "ledge_lower", "shaft_1", "secondary_stone",
           (1.34, 1.34, .16), offset=(0, 0, 2.2),
           geometry_hint=GeometryHint.BOX),
        _p("single", "ledge_upper", "shaft_2", "secondary_stone",
           (1.26, 1.26, .16), offset=(0, 0, 3.8),
           geometry_hint=GeometryHint.BOX),
        # Observation level: wider than the shaft, with a parapet.
        _p("single", "observation", "shaft_3", "primary_stone",
           (1.5, 1.5, .8), offset=(0, 0, 5.6),
           geometry_hint=GeometryHint.CYLINDER, tags=("silhouette",)),
        _p("battlement_ring", "merlon", "observation", "secondary_stone",
           (.22, .22, .34), offset=(0, 0, 6.16), spread=.7, count=8,
           geometry_hint=GeometryHint.BOX),
        _p("single", "roof", "observation", "roof", (1.36, 1.36, 1.3),
           offset=(0, 0, 6.9), geometry_hint=GeometryHint.CONE,
           attachment=AttachmentKind.BOTTOM, tags=("silhouette",)),
        # Readable entrance at the base.
        _p("framed_opening", "door", "foundation_1", "dark_wood",
           (.52, .95, .4), offset=(1.0, 0, .78),
           geometry_hint=GeometryHint.BOX, tags=("opening",)),
        # Arched windows up the shaft.
        _p("framed_opening", "window_mid", "shaft_2", "emissive_window",
           (.24, .42, .3), offset=(.72, 0, 2.9),
           geometry_hint=GeometryHint.BOX, tags=("opening",)),
        _p("framed_opening", "window_high", "shaft_3", "emissive_window",
           (.24, .42, .3), offset=(.7, 0, 4.6),
           geometry_hint=GeometryHint.BOX, tags=("opening",)),
    ),
    keywords=("watchtower", "lookout", "belfry", "minaret"),
)

CONTAINER = ObjectRecipe(
    family=ObjectFamily.CONTAINER,
    overall_dimensions=(1.2, .8, .9),
    root=_p("single", "body", None, "dark_wood", (.55, .36, .26),
            offset=(0, 0, .26), geometry_hint=GeometryHint.BOX),
    parts=(
        _p("single", "lid", "body", "dark_wood", (.55, .36, .18),
           offset=(0, 0, .62), geometry_hint=GeometryHint.SHELL,
           attachment=AttachmentKind.TOP, tags=("silhouette",)),
        _p("repeated_band", "band", "body", "metal", (.05, .38, .28),
           offset=(0, 0, .26), spread=.9, count=3,
           geometry_hint=GeometryHint.BOX),
        _p("single", "lock", "body", "metal", (.09, .12, .14),
           offset=(.56, 0, .46), geometry_hint=GeometryHint.BOX,
           attachment=AttachmentKind.FRONT),
        _p("bilateral_appendages", "foot", "body", "metal", (.09, .09, .08),
           offset=(.4, 0, .04), spread=.28, count=4,
           geometry_hint=GeometryHint.BOX, grounded=True),
    ),
    keywords=("chest", "crate", "trunk", "coffer", "strongbox"),
)

PRODUCT = ObjectRecipe(
    family=ObjectFamily.PRODUCT,
    overall_dimensions=(1.0, 1.0, 1.6),
    root=_p("single", "base", None, "dark_mechanical", (.42, .42, .08),
            offset=(0, 0, .04), geometry_hint=GeometryHint.DISC,
            grounded=True),
    parts=(
        _p("segmented_chain", "column", "base", "metal", (.3, .1, .1),
           offset=(0, 0, .5), count=3, taper=.85,
           orientation=(0, 90, 0), geometry_hint=GeometryHint.TAPERED),
        _p("single", "housing", "column_3", "painted_metal", (.34, .34, .3),
           offset=(0, 0, 1.32), geometry_hint=GeometryHint.CONE,
           attachment=AttachmentKind.TOP, tags=("silhouette",)),
        _p("single", "emitter", "housing", "emissive", (.16, .16, .1),
           offset=(0, 0, 1.18), geometry_hint=GeometryHint.DISC,
           attachment=AttachmentKind.BOTTOM),
    ),
    keywords=("lamp", "light fixture", "speaker", "bottle", "appliance"),
)

# A family may offer several data-driven layouts; match_family picks the
# family and named_recipe picks the layout. Neither is a generator.
NAMED_RECIPES: dict[str, ObjectRecipe] = {
    "watchtower": WATCHTOWER,
}

RECIPES: dict[ObjectFamily, ObjectRecipe] = {
    ObjectFamily.BLADED_TOOL: BLADED_TOOL,
    ObjectFamily.MECHANICAL_FIGURE: MECHANICAL_FIGURE,
    ObjectFamily.VEHICLE: VEHICLE,
    ObjectFamily.ARCHITECTURE: ARCHITECTURE,
    ObjectFamily.CONTAINER: CONTAINER,
    ObjectFamily.PRODUCT: PRODUCT,
}


DEFAULT_FAMILY = ObjectFamily.PRODUCT


def _word_pattern(keyword: str) -> str:
    """Word-boundary pattern for one keyword, tolerating a plural s."""
    return rf"\b{re.escape(keyword)}s?\b"


def match_family(prompt: str) -> ObjectFamily | None:
    """Return a family only when prompt keywords actually identify one.

    Matching is word-boundary based on purpose: substring matching made
    "a windmill with four blades" look like a sword. An unmatched prompt
    returns None so the planner handles it instead of a wrong recipe.
    """
    lowered = prompt.lower()
    best: tuple[int, ObjectFamily] | None = None
    for family, recipe in RECIPES.items():
        score = sum(
            1 for keyword in recipe.keywords
            if re.search(_word_pattern(keyword), lowered)
        )
        if score and (best is None or score > best[0]):
            best = (score, family)
    return best[1] if best is not None else None


def classify_family(prompt: str) -> ObjectFamily:
    """Deterministic family classification with a safe default."""
    return match_family(prompt) or DEFAULT_FAMILY


def get_recipe(family: ObjectFamily) -> ObjectRecipe:
    try:
        return RECIPES[family]
    except KeyError as exc:
        raise ValueError(f"No recipe registered for {family}") from exc


def named_recipe(prompt: str) -> ObjectRecipe | None:
    """Pick a named layout within a family when the prompt names one."""
    lowered = prompt.lower()
    for recipe in NAMED_RECIPES.values():
        if any(
            re.search(_word_pattern(keyword), lowered)
            for keyword in recipe.keywords
        ):
            return recipe
    return None
