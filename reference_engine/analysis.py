"""Measure a reference clip and derive a reusable motion style.

The measurements are deliberately simple and reproducible: per-sampled-frame
foreground statistics, frame-to-frame differences, and edge density. From the
resulting activity envelope we infer where the action lives and how it is
organised in time.

This is reference analysis, not motion capture. Nothing here recovers a
skeleton or a pose.
"""

from __future__ import annotations

import statistics
from pathlib import Path

from .models import (
    MotionPhaseKind, MotionPhaseWindow, MotionStyleSpecification,
    ReferenceMotionAnalysis, SampledFrame, ShotBoundary, StyleLevel,
)

# How far a pixel must sit from the dominant luminance to count as subject.
BACKGROUND_TOLERANCE = 18
# A cut produces a frame difference far above the local norm. The floor sits
# above what in-shot motion produces and below a real transition.
SHOT_BOUNDARY_MULTIPLIER = 3.2
SHOT_BOUNDARY_FLOOR = .10
# The action section is where activity clears this share of its peak.
ACTIVE_THRESHOLD = .28
# A segment shorter than this share of the clip is a transition, not a shot.
MIN_SEGMENT_FRACTION = .12


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round(fraction * (len(ordered) - 1)))))
    return ordered[index]


def analyze_video(
    path: str | Path, *, max_samples: int = 120, contact_sheet: Path | None = None,
    contact_sheet_columns: int = 6,
) -> ReferenceMotionAnalysis:
    """Sample a video and measure its motion statistics.

    ``max_samples`` frames are taken evenly across the clip, so the result
    never depends on a single frame.
    """
    import cv2
    import numpy as np

    source = Path(path)
    if not source.is_file():
        raise ValueError(f"Reference video not found: {source}")

    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise ValueError(f"Reference video could not be opened: {source}")
    try:
        fps = float(capture.get(cv2.CAP_PROP_FPS)) or 30.0
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        duration = frame_count / fps if fps else 0.0
        if frame_count <= 1:
            raise ValueError("Reference video has no usable frames")

        sample_count = min(max_samples, frame_count)
        indices = [
            int(round(i * (frame_count - 1) / max(1, sample_count - 1)))
            for i in range(sample_count)
        ]

        samples: list[SampledFrame] = []
        thumbnails: list = []
        previous_gray = None
        previous_mask = None
        for index in indices:
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = capture.read()
            if not ok or frame is None:
                continue
            small = cv2.resize(frame, (256, 144), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

            # Foreground estimate: everything that differs from the frame's
            # dominant luminance, which for a rendered subject is its flat
            # background. Orienting the mask by whichever side is currently
            # the minority instead makes it flip polarity mid-clip, which
            # fabricates enormous silhouette "changes" the subject never made.
            histogram = cv2.calcHist([gray], [0], None, [64], [0, 256])
            background = int(histogram.argmax()) * 4 + 2
            mask = (
                (cv2.absdiff(gray, np.full_like(gray, background))
                 > BACKGROUND_TOLERANCE).astype(np.uint8) * 255
            )
            occupancy = float(mask.mean() / 255.0)

            points = np.argwhere(mask > 0)
            if points.size:
                centroid_y = float(points[:, 0].mean() / mask.shape[0])
                centroid_x = float(points[:, 1].mean() / mask.shape[1])
                extent_y = float(
                    (points[:, 0].max() - points[:, 0].min()) / mask.shape[0]
                )
                extent_x = float(
                    (points[:, 1].max() - points[:, 1].min()) / mask.shape[1]
                )
            else:
                centroid_x = centroid_y = .5
                extent_x = extent_y = 0.0

            # Outline change is measured on the edge map, not on the
            # foreground mask: edges cannot flip polarity, and a moving
            # contour is exactly what "silhouette change" means.
            edges = cv2.Canny(gray, 60, 160)
            if previous_gray is None:
                frame_delta = 0.0
                silhouette_delta = 0.0
            else:
                frame_delta = float(
                    cv2.absdiff(gray, previous_gray).mean() / 255.0
                )
                silhouette_delta = float(
                    (cv2.absdiff(edges, previous_mask) > 0).mean()
                )
            samples.append(SampledFrame(
                index=index, timestamp=round(index / fps, 4),
                occupancy=round(occupancy, 5),
                centroid_x=round(centroid_x, 5), centroid_y=round(centroid_y, 5),
                extent_x=round(extent_x, 5), extent_y=round(extent_y, 5),
                frame_delta=round(frame_delta, 5),
                silhouette_delta=round(silhouette_delta, 5),
                edge_density=round(float((edges > 0).mean()), 5),
                mean_luminance=round(float(gray.mean() / 255.0), 5),
            ))
            previous_gray, previous_mask = gray, edges
            if contact_sheet is not None:
                thumbnails.append(cv2.resize(
                    frame, (256, 144), interpolation=cv2.INTER_AREA
                ))

        if contact_sheet is not None and thumbnails:
            _write_contact_sheet(
                thumbnails, contact_sheet, contact_sheet_columns, cv2, np
            )
    finally:
        capture.release()

    if len(samples) < 4:
        raise ValueError("Reference video produced too few samples to analyse")

    return _summarise(source.name, samples, fps, frame_count, width, height,
                      duration)


def _write_contact_sheet(thumbnails, destination: Path, columns, cv2, np):
    """Retain the sampled frames as one image, as analysis evidence."""
    columns = max(1, columns)
    rows = (len(thumbnails) + columns - 1) // columns
    tile_h, tile_w = thumbnails[0].shape[:2]
    sheet = np.zeros((rows * tile_h, columns * tile_w, 3), dtype=np.uint8)
    for position, tile in enumerate(thumbnails):
        row, column = divmod(position, columns)
        sheet[row * tile_h:(row + 1) * tile_h,
              column * tile_w:(column + 1) * tile_w] = tile
    destination.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(destination), sheet)


def _summarise(name, samples, fps, frame_count, width, height, duration):
    interval = (
        samples[1].timestamp - samples[0].timestamp if len(samples) > 1 else 0.0
    )
    deltas = [sample.frame_delta for sample in samples]
    silhouettes = [sample.silhouette_delta for sample in samples]
    occupancies = [sample.occupancy for sample in samples]

    # --- shot boundaries: a cut spikes far above the median difference -----
    median_delta = statistics.median(deltas[1:]) if len(deltas) > 1 else 0.0
    boundary_indices = [
        position for position, sample in enumerate(samples)
        if position > 0 and sample.frame_delta > max(
            median_delta * SHOT_BOUNDARY_MULTIPLIER, SHOT_BOUNDARY_FLOOR
        )
    ]
    boundaries = tuple(
        ShotBoundary(
            samples[position].index, samples[position].timestamp,
            round(samples[position].frame_delta, 4),
        )
        for position in boundary_indices
    )

    # --- activity envelope -------------------------------------------------
    # Silhouette change is what reads as motion; raw pixel difference also
    # fires on lighting and cuts, so it is blended in at lower weight.
    activity = [
        round(.7 * sample.silhouette_delta + .3 * sample.frame_delta, 5)
        for sample in samples
    ]

    # The action lives inside the longest uncut segment. A screen recording
    # that opens on a page and then goes fullscreen produces two enormous
    # transition spikes; measuring the "peak" across the whole clip would
    # simply rediscover those transitions instead of the subject's motion.
    segments = []
    edges = [0, *boundary_indices, len(samples)]
    for start, end in zip(edges, edges[1:]):
        if end - start >= 2:
            segments.append((start, end))
    minimum_span = len(samples) * MIN_SEGMENT_FRACTION
    candidates = [s for s in segments if (s[1] - s[0]) >= minimum_span] or segments
    if candidates:
        # Prefer the longest run; ties go to the more active one.
        first, last = max(
            candidates,
            key=lambda span: (
                span[1] - span[0],
                statistics.fmean(activity[span[0]:span[1]]),
            ),
        )
        # Drop the frames adjacent to a cut: they contain the transition.
        interior_start = first + 1 if first > 0 else first
        interior_end = max(interior_start + 1, last - 1)
    else:
        interior_start, interior_end = 0, len(samples)

    interior = list(range(interior_start, interior_end))
    interior_activity = [activity[i] for i in interior] or activity
    peak_activity = max(interior_activity) or 1.0
    threshold = peak_activity * ACTIVE_THRESHOLD
    active_positions = [i for i in interior if activity[i] >= threshold]
    if active_positions:
        active_start = samples[active_positions[0]].timestamp
        active_end = samples[active_positions[-1]].timestamp
    else:
        active_start = samples[interior_start].timestamp
        active_end = samples[interior_end - 1].timestamp

    # --- subject travel, measured only inside the uncut segment ------------
    interior_samples = [samples[i] for i in interior] or samples
    travel = 0.0
    peak_speed = 0.0
    direction_changes = 0
    previous_sign = 0
    for earlier, later in zip(interior_samples, interior_samples[1:]):
        step = (
            (later.centroid_x - earlier.centroid_x) ** 2
            + (later.centroid_y - earlier.centroid_y) ** 2
        ) ** .5
        travel += step
        peak_speed = max(peak_speed, step)
        drift = later.centroid_x - earlier.centroid_x
        sign = 1 if drift > .004 else -1 if drift < -.004 else 0
        if sign and previous_sign and sign != previous_sign:
            direction_changes += 1
        if sign:
            previous_sign = sign

    # --- acceleration bias: where the energy sits within the active window --
    active_activity = [
        activity[i] for i in interior
        if active_start <= samples[i].timestamp <= active_end
    ] or interior_activity
    half = max(1, len(active_activity) // 2)
    first_half = statistics.fmean(active_activity[:half])
    second_half = statistics.fmean(active_activity[half:])
    total_half = first_half + second_half
    acceleration_bias = (
        round(second_half / total_half, 4) if total_half else .5
    )

    phases = _infer_phases(
        samples, activity, active_start, active_end, interior,
    )

    # Camera motion: whole-frame movement that the silhouette does not
    # explain is most likely the camera rather than the subject. Measured
    # inside the segment so transitions do not masquerade as camera moves.
    camera_motion = round(max(0.0, statistics.fmean([
        sample.frame_delta - sample.silhouette_delta * .5
        for sample in interior_samples[1:]
    ] or [0.0])), 5)

    return ReferenceMotionAnalysis(
        source_name=name,
        duration_seconds=round(duration, 4),
        fps=round(fps, 4),
        width=width, height=height, frame_count=frame_count,
        sample_count=len(samples), sample_interval=round(interval, 4),
        active_start=round(active_start, 4), active_end=round(active_end, 4),
        shot_count=len(boundaries) + 1, shot_boundaries=boundaries,
        phases=phases,
        mean_occupancy=round(statistics.fmean(occupancies), 5),
        peak_occupancy=round(max(occupancies), 5),
        mean_silhouette_delta=round(statistics.fmean(silhouettes), 5),
        peak_silhouette_delta=round(max(silhouettes), 5),
        silhouette_change_index=round(
            min(1.0, _percentile(silhouettes, .9) * 4.0), 4
        ),
        root_travel=round(travel, 5),
        peak_root_speed=round(peak_speed, 5),
        direction_changes=direction_changes,
        acceleration_bias=acceleration_bias,
        camera_motion_index=camera_motion,
        activity_series=tuple(activity),
        samples=tuple(samples),
        notes=(
            f"{len(samples)} frames sampled evenly across {round(duration, 2)}s.",
            "Activity = 0.7*silhouette change + 0.3*frame difference.",
        ),
    )


def _infer_phases(samples, activity, active_start, active_end, interior):
    """Split the active section into an ordered phase structure.

    The peak of the activity envelope anchors the action; the windows either
    side become anticipation and follow-through, and the quiet tail becomes
    settle. This is an inference from an envelope, not annotated key poses.
    """
    # Anchor on the busiest moment strictly inside the active window, so a
    # transition at either edge cannot become the action peak.
    inner = [
        i for i in interior
        if active_start < samples[i].timestamp < active_end
    ] or list(interior) or list(range(len(samples)))
    peak_index = max(inner, key=lambda i: activity[i])
    peak_time = samples[peak_index].timestamp

    def window(kind, start, end):
        inside = [
            activity[i] for i, sample in enumerate(samples)
            if start <= sample.timestamp <= end
        ] or [0.0]
        local_peak = max(inside)
        local_peak_time = next(
            (
                sample.timestamp for i, sample in enumerate(samples)
                if start <= sample.timestamp <= end
                and activity[i] == local_peak
            ),
            start,
        )
        return MotionPhaseWindow(
            kind=kind, start_time=round(start, 4), end_time=round(end, 4),
            peak_time=round(local_peak_time, 4),
            mean_activity=round(statistics.fmean(inside), 5),
            peak_activity=round(local_peak, 5),
        )

    first = samples[interior[0]].timestamp if interior else samples[0].timestamp
    last = samples[interior[-1]].timestamp if interior else samples[-1].timestamp
    action_span = max(1e-3, active_end - active_start)
    phases = []
    if active_start > first:
        phases.append(window(MotionPhaseKind.NEUTRAL, first, active_start))
    phases.append(window(
        MotionPhaseKind.ANTICIPATION, active_start,
        min(peak_time, active_start + action_span * .3),
    ))
    phases.append(window(
        MotionPhaseKind.ACTION,
        min(peak_time, active_start + action_span * .3), peak_time,
    ))
    phases.append(window(
        MotionPhaseKind.PEAK, peak_time,
        min(active_end, peak_time + action_span * .1),
    ))
    phases.append(window(
        MotionPhaseKind.FOLLOW_THROUGH,
        min(active_end, peak_time + action_span * .1),
        min(active_end, peak_time + action_span * .35),
    ))
    phases.append(window(
        MotionPhaseKind.RECOVERY,
        min(active_end, peak_time + action_span * .35), active_end,
    ))
    if last > active_end:
        phases.append(window(MotionPhaseKind.SETTLE, active_end, last))
    return tuple(phases)


def derive_style(
    analysis: ReferenceMotionAnalysis, *, style_id: str = "reference",
) -> MotionStyleSpecification:
    """Turn measurements into a reusable style profile.

    The profile is intentionally coarse: it carries proportions and levels
    that any subject can apply, not frame numbers from this clip.
    """
    durations = {
        kind: 0.0 for kind in (
            MotionPhaseKind.ANTICIPATION, MotionPhaseKind.ACTION,
            MotionPhaseKind.PEAK, MotionPhaseKind.FOLLOW_THROUGH,
            MotionPhaseKind.RECOVERY, MotionPhaseKind.SETTLE,
        )
    }
    for phase in analysis.phases:
        if phase.kind in durations:
            durations[phase.kind] += max(0.0, phase.duration)

    anticipation = durations[MotionPhaseKind.ANTICIPATION]
    action = durations[MotionPhaseKind.ACTION] + durations[MotionPhaseKind.PEAK]
    follow = durations[MotionPhaseKind.FOLLOW_THROUGH]
    settle = durations[MotionPhaseKind.RECOVERY] + durations[MotionPhaseKind.SETTLE]
    total = anticipation + action + follow + settle
    if total <= 0:
        fractions = (.15, .4, .25, .2)
    else:
        fractions = (
            anticipation / total, action / total, follow / total, settle / total,
        )
    # Keep every phase present: a clip with no anticipation at all cannot
    # express the principles this milestone is built around.
    floors = (.08, .25, .12, .1)
    adjusted = [max(floor, value) for floor, value in zip(floors, fractions)]
    scale = sum(adjusted)
    anticipation, action, follow, settle = (
        round(value / scale, 6) for value in adjusted
    )
    # Absorb rounding drift so the fractions sum to exactly one.
    settle = round(1.0 - (anticipation + action + follow), 6)

    energy = (
        StyleLevel.HIGH if analysis.silhouette_change_index >= .55
        else StyleLevel.MEDIUM if analysis.silhouette_change_index >= .3
        else StyleLevel.LOW
    )
    shots_per_second = analysis.shot_count / max(1e-6, analysis.duration_seconds)
    camera_pacing = (
        StyleLevel.HIGH if shots_per_second >= .35
        else StyleLevel.MEDIUM if shots_per_second >= .12
        else StyleLevel.LOW
    )
    # A busy, fast-changing silhouette implies a pronounced chain delay: the
    # extremities are visibly behind the body.
    chain_delay = min(.3, max(.05, analysis.silhouette_change_index * .3))
    return MotionStyleSpecification(
        style_id=style_id,
        energy=energy,
        anticipation_fraction=anticipation,
        action_fraction=action,
        follow_through_fraction=follow,
        settle_fraction=settle,
        chain_delay=round(chain_delay, 4),
        chain_damping=round(min(.6, max(.2, 1.0 - analysis.acceleration_bias)), 4),
        acceleration_bias=round(
            min(1.0, max(0.0, analysis.acceleration_bias)), 4
        ),
        silhouette_change_target=round(analysis.silhouette_change_index, 4),
        overshoot=round(min(.2, analysis.peak_root_speed * 2.0), 4),
        camera_pacing=camera_pacing,
        source=analysis.source_name,
        notes=(
            "Derived from measured frame statistics, not from pose tracking.",
            f"active section {analysis.active_start}s..{analysis.active_end}s",
        ),
    )
