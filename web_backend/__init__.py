"""FastAPI adapter over platform_runtime; no generation logic lives here."""

from .app import create_app

__all__ = ["create_app"]
