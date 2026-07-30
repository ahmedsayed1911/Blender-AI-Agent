"""Deterministic camera framing from semantic bounds.

Chooses a presentation preset from the object's family and proportions so a
tall sword, a wide spaceship, and a building are each framed usefully instead
of leaving the previous large empty frame.
"""

from __future__ import annotations

from .models import CameraFraming, ObjectFamily

# Presets are fixed data, never model-supplied.
_PRESETS = {
    "studio_three_quarter": CameraFraming(
        "studio_three_quarter", (-.75, 1.0, -.42), 1.0,
    ),
    "tall_three_quarter": CameraFraming(
        "tall_three_quarter", (-.62, 1.0, -.30), 1.08, elevation_bias=.12,
    ),
    "wide_three_quarter": CameraFraming(
        "wide_three_quarter", (-.92, 1.0, -.34), 1.12,
    ),
    "elevated_architectural": CameraFraming(
        "elevated_architectural", (-.85, 1.0, -.62), 1.15, elevation_bias=.28,
    ),
    "dramatic_three_quarter": CameraFraming(
        "dramatic_three_quarter", (-.72, 1.0, -.32), 1.0,
    ),
    # A winged creature framed on its full span leaves the body small. These
    # two presets let a caller choose which reading matters. Margins stay
    # within MIN_MARGIN..MAX_MARGIN, the range frame_camera_on_objects accepts.
    "creature_body_focus": CameraFraming(
        "creature_body_focus", (-.78, 1.0, -.26), 1.02,
    ),
    "creature_full_span": CameraFraming(
        "creature_full_span", (-.55, 1.0, -.34), 1.24,
    ),
}

# The controlled framing tool rejects anything outside this range; a preset
# that violates it cannot render at all.
MIN_MARGIN, MAX_MARGIN = 1.0, 3.0

_FAMILY_DEFAULT = {
    ObjectFamily.BLADED_TOOL: "tall_three_quarter",
    ObjectFamily.MECHANICAL_FIGURE: "tall_three_quarter",
    ObjectFamily.VEHICLE: "wide_three_quarter",
    ObjectFamily.ARCHITECTURE: "elevated_architectural",
    ObjectFamily.CREATURE: "dramatic_three_quarter",
    ObjectFamily.PRODUCT: "studio_three_quarter",
    ObjectFamily.CONTAINER: "studio_three_quarter",
}


def select_camera_framing(
    family: ObjectFamily, dimensions: tuple[float, float, float],
    *, preset_override: str | None = None,
) -> CameraFraming:
    """Pick a framing preset from family plus measured proportions."""
    width, depth, height = (max(1e-6, float(value)) for value in dimensions)
    footprint = max(width, depth)
    if preset_override and preset_override in _PRESETS:
        chosen = _PRESETS[preset_override]
        return CameraFraming(
            chosen.preset, chosen.view_direction, chosen.margin,
            chosen.elevation_bias, (f"override={preset_override}",),
        )
    preset = _PRESETS[_FAMILY_DEFAULT.get(family, "studio_three_quarter")]
    notes: list[str] = [f"family={family.value}"]

    # Proportion overrides so an unusual instance is still framed sensibly.
    if height >= footprint * 2.0 and preset.preset != "elevated_architectural":
        preset = _PRESETS["tall_three_quarter"]
        notes.append("tall_proportion_override")
    elif footprint >= height * 2.0:
        preset = _PRESETS["wide_three_quarter"]
        notes.append("wide_proportion_override")

    # Presets look along +Y, which reads a subject whose length runs along X.
    # When the subject is instead widest across Y -- a dragon's wingspan, a
    # wide fin -- looking along Y sees that span edge-on, so swap the
    # horizontal look axis to put the widest extent across the frame.
    view = preset.view_direction
    if depth > width * 1.15:
        view = (view[1], view[0], view[2])
        notes.append("cross_axis_view_override")

    return CameraFraming(
        preset.preset, view, preset.margin,
        preset.elevation_bias, tuple(notes),
    )
