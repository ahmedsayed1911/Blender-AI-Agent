"""Propose semantic structures on the host for Blender validators.

Blender's bundled Python has no HTTP client, so the structure planner cannot
run inside Blender. This script calls the planner from the host interpreter
and writes validated structure JSON that a Blender validator can load with
``--structures <file>``.

Usage::

    python scripts/plan_structures.py out.json rocket="Create a ..." windmill="Create a ..."
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from general_3d_engine import parse_structure_plan  # noqa: E402
from ollama_adapter.client import OllamaAdapter  # noqa: E402


async def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    destination = Path(sys.argv[1])
    requests: list[tuple[str, str]] = []
    for argument in sys.argv[2:]:
        label, _, prompt = argument.partition("=")
        if not prompt:
            print(f"Skipping malformed argument: {argument}")
            continue
        requests.append((label, prompt))

    adapter = OllamaAdapter()
    structures: dict[str, object] = {}
    for label, prompt in requests:
        raw = await adapter.propose_object_structure(prompt)
        # Fail loudly here rather than silently degrading inside Blender.
        family, root, parts = parse_structure_plan(raw)
        structures[label] = json.loads(raw)
        print(
            f"{label}: family={family.value} root={root.role} "
            f"parts={len(parts)}"
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(structures, indent=1), encoding="utf-8"
    )
    print(f"Wrote {len(structures)} structures to {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
