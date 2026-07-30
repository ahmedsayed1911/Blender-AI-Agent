from __future__ import annotations

from typing import Protocol


class IConfirmationProvider(Protocol):
    async def confirm(self, job_id: str, summary: str) -> bool: ...


class ConsoleConfirmationProvider:
    async def confirm(self, job_id, summary):
        print(summary)
        return input("Execute this job? [y/N] ").strip().lower() in {"y", "yes"}


class AutoApproveConfirmationProvider:
    async def confirm(self, job_id, summary): return True


class InMemoryConfirmationProvider:
    def __init__(self, approved: bool | None = None):
        self.approved = approved
        self.requests: list[tuple[str, str]] = []

    async def confirm(self, job_id, summary):
        self.requests.append((job_id, summary))
        return bool(self.approved)
