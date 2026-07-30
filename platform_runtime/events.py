from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
from typing import Protocol

from .models import ProgressEvent


class IProgressEventSink(Protocol):
    def emit(self, event: ProgressEvent) -> None: ...


class ConsoleProgressSink:
    def emit(self, event):
        print(json.dumps(asdict(event), default=lambda value: value.value))


class InMemoryProgressSink:
    def __init__(self): self.events: list[ProgressEvent] = []
    def emit(self, event): self.events.append(event)


class JsonLinesProgressSink:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, event):
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(
                asdict(event), default=lambda value: value.value
            ) + "\n")


class CompositeProgressSink:
    def __init__(self, *sinks): self.sinks = sinks
    def emit(self, event):
        for sink in self.sinks:
            try:
                sink.emit(event)
            except Exception:
                pass  # observability failure must not corrupt the job
