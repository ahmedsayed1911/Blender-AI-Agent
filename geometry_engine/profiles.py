"""Allowlisted cross-section profiles."""

from __future__ import annotations

from .models import CrossSectionProfile, ProfileType, RefinementLevel


def profile_for_component(component_type: str, level: RefinementLevel) -> CrossSectionProfile:
    kind = {
        "arm": ProfileType.ROUNDED_RECTANGULAR,
        "base": ProfileType.TRUNCATED_CONICAL,
        "shade": ProfileType.TRUNCATED_CONICAL,
        "body": ProfileType.ELLIPTICAL,
        "head": ProfileType.ELLIPTICAL,
        "jaw": ProfileType.TAPERED_RECTANGULAR,
        "leg": ProfileType.ELLIPTICAL,
        "tail": ProfileType.CIRCULAR,
        "horn": ProfileType.CIRCULAR,
        "cable": ProfileType.CIRCULAR,
        "mandible": ProfileType.TAPERED_RECTANGULAR,
        "wing_shoulder": ProfileType.ROUNDED_RECTANGULAR,
        "wing_membrane": ProfileType.TAPERED_RECTANGULAR,
        "ear": ProfileType.CIRCULAR,
        "spine": ProfileType.CIRCULAR,
        # General compositional component types.
        "panel": ProfileType.ROUNDED_RECTANGULAR,
        "support": ProfileType.CIRCULAR,
        "mass": ProfileType.ELLIPTICAL,
        "limb": ProfileType.ROUNDED_RECTANGULAR,
        "blade": ProfileType.TAPERED_RECTANGULAR,
        "shell": ProfileType.ELLIPTICAL,
        "disc": ProfileType.CIRCULAR,
        "tube": ProfileType.CIRCULAR,
        "cone": ProfileType.TRUNCATED_CONICAL,
    }.get(component_type, ProfileType.ELLIPTICAL)
    scale = {RefinementLevel.BLOCKOUT: .8, RefinementLevel.REFINED: 1.0,
             RefinementLevel.PRESENTATION: 1.15}[level]
    return CrossSectionProfile(
        f"profile_{component_type}", kind, (scale, scale),
        .12 if kind in {ProfileType.ROUNDED_RECTANGULAR,
                        ProfileType.TAPERED_RECTANGULAR} else 0.0,
    )
