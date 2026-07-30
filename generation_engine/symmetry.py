"""Deterministic bounded controlled-asymmetry helpers."""

from __future__ import annotations

from dataclasses import replace
from random import Random

from .models import ComponentNode


def apply_controlled_asymmetry(
    left: ComponentNode, right: ComponentNode, *, seed: int,
    maximum_fraction: float,
) -> tuple[ComponentNode, ComponentNode]:
    if left.symmetry_group != right.symmetry_group \
            or left.symmetry_group is None:
        raise ValueError("Components do not belong to the same symmetry group")
    if not 0 <= maximum_fraction <= .15:
        raise ValueError("controlled asymmetry must be between 0 and 0.15")
    delta = Random(seed).uniform(-maximum_fraction, maximum_fraction)
    left_dimensions = tuple(value*(1+delta/2) for value in left.dimensions)
    right_dimensions = tuple(value*(1-delta/2) for value in right.dimensions)
    return (
        replace(left, dimensions=left_dimensions),
        replace(right, dimensions=right_dimensions),
    )
