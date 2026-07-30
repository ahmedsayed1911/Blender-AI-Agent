from __future__ import annotations

import pytest

from core.camera_framing import combined_bounds, fit_distance
from core.render_validation import analyze_rgba_pixels


def test_combined_world_bounds_and_camera_fit():
    low, high = combined_bounds([
        [(-2, -1, 0), (2, 1, 3)],
        [(4, -3, -1), (5, 2, 2)],
    ])
    assert low == (-2.0, -3.0, -1.0)
    assert high == (5.0, 2.0, 3.0)
    center, radius, distance = fit_distance(low, high, 0.8, 1.15)
    assert center == (1.5, -0.5, 1.0)
    assert radius > 0
    assert distance > radius


def test_zero_size_bounds_rejected():
    with pytest.raises(ValueError, match="zero size"):
        combined_bounds([[(1, 1, 1), (1, 1, 1)]])


def rgba(width, height, pixel):
    return list(pixel) * (width * height)


def test_near_uniform_and_background_only_rejected():
    uniform = analyze_rgba_pixels(rgba(4, 4, (.2, .2, .2, 1)), 4, 4)
    assert not uniform.content_valid
    assert uniform.luminance_stddev == pytest.approx(0)
    nearly = rgba(10, 10, (.2, .2, .2, 1))
    nearly[4 * 55:4 * 55 + 4] = [.205, .205, .205, 1]
    assert not analyze_rgba_pixels(nearly, 10, 10).content_valid


def test_content_variance_succeeds():
    pixels = rgba(10, 10, (.1, .1, .1, 1))
    for index in range(22, 78):
        pixels[index * 4:index * 4 + 4] = [.8, .4, .2, 1]
    stats = analyze_rgba_pixels(pixels, 10, 10)
    assert stats.content_valid
    assert stats.changed_pixel_percentage > 50
    assert stats.luminance_max > stats.luminance_min
    assert stats.blank_space_percentage < 50
    assert stats.center_region_content_percentage > 0
    assert stats.edge_density_center > 0
