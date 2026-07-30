"""
Import bootstrap for the Blender add-on.

Ensures the monorepo ``core`` package is importable when the add-on lives
next to ``core/`` (development layout) or when Blender's add-ons path
already includes the repo root.
"""

from __future__ import annotations

import sys
from pathlib import Path


def ensure_core_on_path() -> bool:
    """
    Make sure ``import core`` works.

    Returns:
        True if ``core`` is importable after this call.
    """
    try:
        import core  # noqa: F401

        return True
    except ImportError:
        pass

    here = Path(__file__).resolve().parent
    candidates = [
        here.parent,  # monorepo root: Blender-AI-Agent/
        here / "vendor",  # optional vendored layout
    ]
    for candidate in candidates:
        core_dir = candidate / "core"
        if core_dir.is_dir() and (core_dir / "__init__.py").is_file():
            path_str = str(candidate)
            if path_str not in sys.path:
                sys.path.insert(0, path_str)
            try:
                import core  # noqa: F401

                return True
            except ImportError:
                continue
    return False


# Run on import so sibling modules can ``from core...`` safely.
CORE_AVAILABLE: bool = ensure_core_on_path()
