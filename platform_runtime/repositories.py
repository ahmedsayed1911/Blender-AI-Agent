from __future__ import annotations

from dataclasses import asdict, fields, is_dataclass
from enum import Enum
import json
import sqlite3
from pathlib import Path
from typing import Any, Protocol

from .models import (
    Artifact, ArtifactType, DesignRevision, GenerationJob, JobError,
    JobStage, JobStatus, ProgressEvent, Project,
)


class IRepository(Protocol):
    def save(self, entity: Any) -> None: ...
    def get(self, entity_id: str) -> Any | None: ...


IProjectRepository = IJobRepository = IRevisionRepository = IArtifactRepository = IRepository


def _json(value):
    return json.dumps(asdict(value), default=lambda item: item.value
                      if isinstance(item, Enum) else item, ensure_ascii=False)


class SQLiteRepository:
    def __init__(self, path: str | Path, kind: str, model):
        self.path, self.kind, self.model = Path(path), kind, model
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS entities("
                       "kind TEXT, id TEXT, payload TEXT, PRIMARY KEY(kind,id))")

    def save(self, entity):
        key = getattr(entity, next(
            field.name for field in fields(entity) if field.name.endswith("_id")
        ))
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT OR REPLACE INTO entities VALUES(?,?,?)",
                       (self.kind, key, _json(entity)))

    def get(self, entity_id):
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT payload FROM entities WHERE kind=? AND id=?",
                (self.kind, entity_id),
            ).fetchone()
        return self._decode(json.loads(row[0])) if row else None

    def list(self):
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT payload FROM entities WHERE kind=? ORDER BY rowid",
                (self.kind,),
            ).fetchall()
        return [self._decode(json.loads(row[0])) for row in rows]

    def _decode(self, raw):
        if self.model is GenerationJob:
            raw["status"], raw["stage"] = JobStatus(raw["status"]), JobStage(raw["stage"])
            if raw.get("error"):
                raw["error"]["stage"] = JobStage(raw["error"]["stage"])
                raw["error"] = JobError(**raw["error"])
        elif self.model is Artifact:
            raw["type"] = ArtifactType(raw["type"])
        elif self.model is ProgressEvent:
            raw["status"], raw["stage"] = JobStatus(raw["status"]), JobStage(raw["stage"])
            raw["artifact_ids"] = tuple(raw["artifact_ids"])
        elif self.model is DesignRevision:
            raw["artifact_ids"] = tuple(raw["artifact_ids"])
        return self.model(**raw)


class PlatformRepositories:
    def __init__(self, path="artifacts/platform/platform.db"):
        self.projects = SQLiteRepository(path, "project", Project)
        self.jobs = SQLiteRepository(path, "job", GenerationJob)
        self.revisions = SQLiteRepository(path, "revision", DesignRevision)
        self.artifacts = SQLiteRepository(path, "artifact", Artifact)
        self.events = SQLiteRepository(path, "event", ProgressEvent)
