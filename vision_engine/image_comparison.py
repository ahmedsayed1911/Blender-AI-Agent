"""Independent pixel metrics: evidence of change, never aesthetic judgment."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat


@dataclass(frozen=True, slots=True)
class DeterministicImageComparison:
    before_sha256: str
    after_sha256: str
    dimensions: tuple[int, int]
    mean_absolute_pixel_difference: float
    changed_pixel_percentage: float
    luminance_mean_before: float
    luminance_mean_after: float
    luminance_mean_delta: float
    edge_density_before: float
    edge_density_after: float
    edge_density_delta: float
    subject_coverage_before: float
    subject_coverage_after: float
    subject_coverage_delta: float


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _edge_density(image: Image.Image) -> float:
    edges = image.convert("L").filter(ImageFilter.FIND_EDGES)
    return sum(value > 24 for value in edges.getdata()) / (image.width*image.height) * 100


def _coverage(image: Image.Image) -> float:
    rgb = image.convert("RGB")
    background = rgb.getpixel((0, 0))
    changed = sum(
        max(abs(pixel[i]-background[i]) for i in range(3)) > 18
        for pixel in rgb.getdata()
    )
    return changed / (rgb.width*rgb.height) * 100


def compare_images(before: str | Path, after: str | Path) -> DeterministicImageComparison:
    before_path, after_path = Path(before), Path(after)
    with Image.open(before_path) as first_raw, Image.open(after_path) as second_raw:
        first, second = first_raw.convert("RGB"), second_raw.convert("RGB")
        if first.size != second.size:
            raise ValueError("Before/after image dimensions must match")
        difference = ImageChops.difference(first, second)
        mean_abs = sum(ImageStat.Stat(difference).mean) / 3
        changed = sum(max(pixel) > 8 for pixel in difference.getdata())
        pixels = first.width * first.height
        before_lum = ImageStat.Stat(first.convert("L")).mean[0]
        after_lum = ImageStat.Stat(second.convert("L")).mean[0]
        before_edges, after_edges = _edge_density(first), _edge_density(second)
        before_coverage, after_coverage = _coverage(first), _coverage(second)
        return DeterministicImageComparison(
            _sha(before_path), _sha(after_path), first.size, mean_abs,
            changed / pixels * 100, before_lum, after_lum,
            after_lum-before_lum, before_edges, after_edges,
            after_edges-before_edges, before_coverage, after_coverage,
            after_coverage-before_coverage,
        )
