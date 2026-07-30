"""Run the Milestone 2 Blender bridge in factory-startup background mode."""

from __future__ import annotations

import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

import blender_addon
from blender_addon.runtime import get_runtime

blender_addon.register()
runtime = get_runtime()
if runtime is None:
    raise RuntimeError("Blender bridge runtime is disabled")
print("BLENDER_BRIDGE_READY", flush=True)
try:
    while True:
        runtime.poll_once()
        time.sleep(0.01)
except KeyboardInterrupt:
    pass
finally:
    blender_addon.unregister()
