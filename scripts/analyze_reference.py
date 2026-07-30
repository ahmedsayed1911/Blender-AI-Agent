"""Analyse the supplied reference clip and retain the evidence.

    python scripts/analyze_reference.py "<path to mp4>"

Writes the measured analysis, the derived style profile, and a contact sheet
of every sampled frame into artifacts/reference/.
"""
from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from reference_engine import analyze_video, derive_style  # noqa: E402

DESTINATION = PROJECT / "artifacts" / "reference"


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: analyze_reference.py <video>")
        return 2
    source = Path(sys.argv[1])
    samples = int(sys.argv[2]) if len(sys.argv) > 2 else 120
    DESTINATION.mkdir(parents=True, exist_ok=True)

    analysis = analyze_video(
        source, max_samples=samples,
        contact_sheet=DESTINATION / "reference_contact_sheet.png",
    )
    style = derive_style(analysis)

    (DESTINATION / "reference_analysis.json").write_text(
        json.dumps(asdict(analysis), indent=1, default=str), encoding="utf-8",
    )
    (DESTINATION / "reference_style.json").write_text(
        json.dumps(asdict(style), indent=1, default=str), encoding="utf-8",
    )

    print(f"SOURCE= {analysis.source_name}")
    print(f"RESOLUTION= {analysis.width}x{analysis.height}")
    print(f"FPS= {analysis.fps}")
    print(f"FRAMES= {analysis.frame_count}")
    print(f"DURATION_S= {analysis.duration_seconds}")
    print(f"SAMPLES= {analysis.sample_count} every {analysis.sample_interval}s")
    print(f"ACTIVE= {analysis.active_start}s..{analysis.active_end}s "
          f"({analysis.active_duration}s)")
    print(f"SHOTS= {analysis.shot_count}")
    print("SHOT_TIMES=", [round(b.timestamp, 2) for b in analysis.shot_boundaries])
    print(f"MEAN_OCCUPANCY= {analysis.mean_occupancy}")
    print(f"PEAK_OCCUPANCY= {analysis.peak_occupancy}")
    print(f"MEAN_SILHOUETTE_DELTA= {analysis.mean_silhouette_delta}")
    print(f"PEAK_SILHOUETTE_DELTA= {analysis.peak_silhouette_delta}")
    print(f"SILHOUETTE_CHANGE_INDEX= {analysis.silhouette_change_index}")
    print(f"ROOT_TRAVEL= {analysis.root_travel}")
    print(f"PEAK_ROOT_SPEED= {analysis.peak_root_speed}")
    print(f"DIRECTION_CHANGES= {analysis.direction_changes}")
    print(f"ACCELERATION_BIAS= {analysis.acceleration_bias}")
    print(f"CAMERA_MOTION_INDEX= {analysis.camera_motion_index}")
    print("PHASES=")
    for phase in analysis.phases:
        print(f"   {phase.kind.value:15s} {phase.start_time:6.2f}..{phase.end_time:6.2f}s"
              f" dur={phase.duration:5.2f} peak_t={phase.peak_time:6.2f}"
              f" mean_act={phase.mean_activity:.4f} peak_act={phase.peak_activity:.4f}")
    print("STYLE=")
    for key, value in asdict(style).items():
        if key != "notes":
            print(f"   {key}= {value}")
    print(f"WROTE= {DESTINATION}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
