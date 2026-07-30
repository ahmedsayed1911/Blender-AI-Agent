"""Sample a generated clip into a contact sheet of its motion phases.

Used both for human review and as the read-only input to the vision critic:
one image showing several meaningful phases says far more about whether motion
reads than any single frame.

    python scripts/motion_contact_sheet.py <video.mp4> [columns]
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

DESTINATION = PROJECT / "artifacts" / "motion"


def build_sheet(video: Path, *, columns: int = 6, rows: int = 3,
                destination: Path | None = None) -> Path:
    import cv2
    import numpy as np

    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise ValueError(f"cannot open {video}")
    try:
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        wanted = columns * rows
        indices = [
            int(round(i * (total - 1) / max(1, wanted - 1)))
            for i in range(wanted)
        ]
        tiles = []
        for index in indices:
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = capture.read()
            if ok and frame is not None:
                tiles.append(cv2.resize(frame, (256, 256),
                                        interpolation=cv2.INTER_AREA))
    finally:
        capture.release()
    if not tiles:
        raise ValueError(f"no frames read from {video}")

    used_rows = (len(tiles) + columns - 1) // columns
    height, width = tiles[0].shape[:2]
    sheet = np.zeros((used_rows * height, columns * width, 3), dtype=np.uint8)
    for position, tile in enumerate(tiles):
        row, column = divmod(position, columns)
        sheet[row * height:(row + 1) * height,
              column * width:(column + 1) * width] = tile
    target = destination or (DESTINATION / f"{video.stem}-phases.png")
    target.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(target), sheet)
    return target


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: motion_contact_sheet.py <video.mp4> [columns] [rows]")
        return 2
    video = Path(sys.argv[1])
    columns = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    rows = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    target = build_sheet(video, columns=columns, rows=rows)
    print(f"SHEET= {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
