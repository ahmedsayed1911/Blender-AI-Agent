from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
from typing import Protocol

from .models import (
    Artifact, ArtifactManifest, ArtifactType, new_id, now,
)


class IArtifactStore(Protocol):
    def put_bytes(self, *, project_id: str, revision_id: str, job_id: str,
                  artifact_type: ArtifactType, relative_name: str,
                  data: bytes, mime_type: str) -> Artifact: ...


def safe_name(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", value):
        raise ValueError("Invalid artifact filename")
    if value in {".", ".."} or ":" in value or "\\" in value:
        raise ValueError("Unsafe artifact filename")
    return value


class LocalArtifactStore:
    def __init__(self, root="artifacts"):
        self.root = Path(root).resolve()

    def _key(self, project_id, revision_id, category, name):
        safe_name(project_id); safe_name(revision_id); safe_name(name)
        key = PurePosixPath(
            "projects", project_id, "revisions", revision_id, category, name
        )
        target = (self.root / Path(*key.parts)).resolve()
        if self.root not in target.parents:
            raise ValueError("Artifact path escapes controlled storage")
        return key.as_posix(), target

    def put_bytes(self, *, project_id, revision_id, job_id, artifact_type,
                  relative_name, data, mime_type):
        category = {
            ArtifactType.PNG_PREVIEW: "previews",
            ArtifactType.PNG_THUMBNAIL: "previews",
            ArtifactType.BLEND_PROJECT: "models",
            ArtifactType.GLB_MODEL: "models",
            ArtifactType.GLTF_MODEL: "models",
            ArtifactType.MP4_TURNTABLE: "videos",
            ArtifactType.WEBM_TURNTABLE: "videos",
            ArtifactType.MP4_ANIMATION: "videos",
            ArtifactType.VIDEO_THUMBNAIL: "previews",
            ArtifactType.LOG_FILE: "logs",
        }.get(artifact_type, "metadata")
        key, target = self._key(
            project_id, revision_id, category, safe_name(relative_name)
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return Artifact(
            new_id("art"), project_id, revision_id, job_id, artifact_type,
            key, mime_type, len(data), hashlib.sha256(data).hexdigest(),
        )

    def put_file(self, source, **kwargs):
        return self.put_bytes(data=Path(source).read_bytes(), **kwargs)

    def put_json(self, value, **kwargs):
        data = json.dumps(
            value, indent=2, ensure_ascii=False,
            default=lambda item: item.value if hasattr(item, "value") else item,
        ).encode()
        return self.put_bytes(data=data, mime_type="application/json", **kwargs)

    def manifest(self, *, project_id, revision_id, job_id, artifacts,
                 versions):
        manifest = ArtifactManifest(
            project_id, revision_id, job_id, tuple(artifacts), now(),
            versions.get("generators", {}), versions.get("models", {}),
            versions.get("blender", "unknown"),
            versions.get("prompts", {}),
        )
        artifact = self.put_json(
            asdict(manifest), project_id=project_id,
            revision_id=revision_id, job_id=job_id,
            artifact_type=ArtifactType.JSON_MANIFEST,
            relative_name="manifest.json",
        )
        return manifest, artifact

    def resolve(self, artifact: Artifact) -> Path:
        key = PurePosixPath(artifact.storage_key)
        if key.is_absolute() or ".." in key.parts:
            raise ValueError("Unsafe artifact storage key")
        target = (self.root / Path(*key.parts)).resolve()
        if self.root not in target.parents or not target.is_file():
            raise FileNotFoundError(artifact.artifact_id)
        return target
