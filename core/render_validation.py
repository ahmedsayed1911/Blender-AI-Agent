"""Deterministic pixel-content checks without a vision model."""

from __future__ import annotations

from math import sqrt
from statistics import fmean, pstdev
from typing import Sequence

from core.visual_models import RenderContentStats


def analyze_rgba_pixels(
    pixels: Sequence[float], width: int, height: int, *,
    difference_threshold: float = 0.04,
    minimum_changed_percentage: float = 1.0,
    minimum_luminance_stddev: float = 0.01,
) -> RenderContentStats:
    if width <= 0 or height <= 0 or len(pixels) != width * height * 4:
        raise ValueError("RGBA pixel buffer dimensions are invalid")
    rgb = [
        (float(pixels[i]), float(pixels[i + 1]), float(pixels[i + 2]))
        for i in range(0, len(pixels), 4)
    ]
    corners = (rgb[0], rgb[width - 1], rgb[(height - 1) * width], rgb[-1])
    background = tuple(fmean(c[channel] for c in corners)
                       for channel in range(3))
    luminance = [0.2126*r + 0.7152*g + 0.0722*b for r, g, b in rgb]
    changed = sum(
        sqrt(sum((pixel[i] - background[i]) ** 2 for i in range(3)))
        >= difference_threshold for pixel in rgb
    )
    changed_percentage = changed * 100.0 / len(rgb)
    deviation = pstdev(luminance)
    changed_mask = [
        sqrt(sum((pixel[i] - background[i]) ** 2 for i in range(3)))
        >= difference_threshold for pixel in rgb
    ]
    def region_content(x0, x1, y0, y1):
        indexes = [y*width+x for y in range(y0, y1) for x in range(x0, x1)]
        return 100*sum(changed_mask[i] for i in indexes)/max(1, len(indexes))
    lower = region_content(0, width, height*2//3, height)
    center = region_content(width//4, width*3//4, height//4, height*3//4)
    sides = (
        region_content(0, width//4, 0, height)
        + region_content(width*3//4, width, 0, height)
    ) / 2
    edges = [False] * len(luminance)
    for y in range(height):
        for x in range(width):
            index = y*width+x
            if x and abs(luminance[index]-luminance[index-1]) > .04:
                edges[index] = True
            if y and abs(luminance[index]-luminance[index-width]) > .04:
                edges[index] = True
    def edge_density(y0, y1):
        values = edges[y0*width:y1*width]
        return 100*sum(values)/max(1, len(values))
    return RenderContentStats(
        min(luminance), max(luminance), fmean(luminance), deviation,
        background, changed_percentage,
        deviation >= minimum_luminance_stddev
        and changed_percentage >= minimum_changed_percentage,
        100-changed_percentage, lower, center, sides,
        edge_density(0, height//3),
        edge_density(height//3, height*2//3),
        edge_density(height*2//3, height),
    )
