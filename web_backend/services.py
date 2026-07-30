from __future__ import annotations

import asyncio
from collections import deque

from platform_runtime import (
    CancellationRequest, GenerationJob, JobRunner, Project,
)


class DeferredConfirmationProvider:
    def __init__(self, timeout=1800):
        self.timeout = timeout
        self.pending: dict[str, asyncio.Future] = {}

    async def confirm(self, job_id, summary):
        future = asyncio.get_running_loop().create_future()
        self.pending[job_id] = future
        try:
            return await asyncio.wait_for(future, self.timeout)
        finally:
            self.pending.pop(job_id, None)

    def resolve(self, job_id, approved):
        future = self.pending.get(job_id)
        if future is None or future.done():
            return False
        future.set_result(bool(approved))
        return True


class AutoOrDeferredConfirmation:
    def __init__(self, deferred):
        self.deferred = deferred
        self.auto: set[str] = set()

    async def confirm(self, job_id, summary):
        if job_id in self.auto:
            return True
        return await self.deferred.confirm(job_id, summary)


class LocalJobScheduler:
    """FIFO, single-worker in-process scheduler."""
    def __init__(self, runner: JobRunner, repositories):
        self.runner, self.repositories = runner, repositories
        self.queue: asyncio.Queue = asyncio.Queue()
        self.projects: dict[str, Project] = {}
        self._task = None
        self.active_job_id = None
        self.running = False

    async def start(self):
        if self.running: return
        self.running = True
        self._task = asyncio.create_task(self._loop())

    async def shutdown(self):
        self.running = False
        if self._task:
            self._task.cancel()
            try: await self._task
            except asyncio.CancelledError: pass

    async def enqueue(self, project, job):
        self.projects[job.job_id] = project
        self.repositories.projects.save(project)
        self.repositories.jobs.save(job)
        await self.queue.put(job)

    async def _loop(self):
        while self.running:
            job = await self.queue.get()
            self.active_job_id = job.job_id
            try:
                await self.runner.run(self.projects[job.job_id], job)
            except (Exception, asyncio.CancelledError):
                pass
            finally:
                self.active_job_id = None
                self.queue.task_done()

    async def cancel(self, job_id, reason):
        return await self.runner.cancel(CancellationRequest(job_id, reason=reason))

    def inspect(self):
        return {
            "running": self.running, "active_job_id": self.active_job_id,
            "queued": self.queue.qsize(), "concurrency": 1,
        }
