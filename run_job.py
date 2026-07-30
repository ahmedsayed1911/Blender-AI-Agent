"""Thin local CLI over the framework-neutral JobRunner."""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import asdict
import json
import sys

from core.config import RuntimeConfig
from platform_runtime import (
    AutoApproveConfirmationProvider, CancellationRequest,
    CompositeProgressSink, ConsoleConfirmationProvider,
    ConsoleProgressSink, GenerationJob, GenerationSession, JobRunner,
    JsonLinesProgressSink, LocalArtifactStore, LocalBlenderWorker,
    PlatformRepositories, Project, new_id,
)


def _public(value):
    return json.loads(json.dumps(
        asdict(value), default=lambda item: item.value
    ))


def _services(auto_approve=False):
    config = RuntimeConfig.from_env()
    repos = PlatformRepositories()
    artifacts = LocalArtifactStore()
    worker = LocalBlenderWorker(config)
    confirmation = (
        AutoApproveConfirmationProvider()
        if auto_approve else ConsoleConfirmationProvider()
    )
    return config, repos, artifacts, worker, confirmation


async def create(args):
    config, repos, artifacts, worker, confirmation = _services(args.yes)
    project = Project(new_id("prj"), args.name or args.prompt[:48])
    session = GenerationSession(new_id("ses"), project.project_id)
    job = GenerationJob(
        new_id("job"), project.project_id, session.session_id, args.prompt,
        args.domain, quality_mode=args.quality,
    )
    event_path = (
        f"artifacts/projects/{project.project_id}/events/{job.job_id}.jsonl"
    )
    runner = JobRunner(
        repos, artifacts, worker, confirmation,
        CompositeProgressSink(
            ConsoleProgressSink(), JsonLinesProgressSink(event_path)
        ), config,
    )
    result = await runner.run(project, job)
    print("JOB_RESULT=" + json.dumps(_public(result), ensure_ascii=False))
    return 0


def query(args):
    _, repos, _, _, _ = _services()
    if args.command == "status":
        value = repos.jobs.get(args.job_id)
        if value is None: return 1
        print(json.dumps(_public(value), ensure_ascii=False))
    elif args.command == "events":
        values = [
            value for value in repos.events.list()
            if value.job_id == args.job_id
        ]
        print(json.dumps([_public(value) for value in values]))
    elif args.command == "artifacts":
        values = [
            value for value in repos.artifacts.list()
            if value.job_id == args.job_id
        ]
        print(json.dumps([_public(value) for value in values]))
    elif args.command == "cancel":
        value = repos.jobs.get(args.job_id)
        if value is None: return 1
        print(json.dumps({
            "job_id": args.job_id,
            "accepted": False,
            "reason": "No active in-process runner owns this persisted job."
        }))
    elif args.command == "resume":
        value = repos.jobs.get(args.job_id)
        if value is None: return 1
        print(json.dumps({
            "job_id": args.job_id, "status": value.status.value,
            "resumable": False,
            "reason": "Only pre-execution/post-render checkpoints are resumable "
                      "inside their original process in Milestone 7."
        }))
    return 0


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    create_parser = sub.add_parser("create")
    create_parser.add_argument("prompt")
    create_parser.add_argument("--domain", default="auto")
    create_parser.add_argument("--quality", default="balanced",
                               choices=["fast", "balanced", "quality"])
    create_parser.add_argument("--name")
    create_parser.add_argument("--yes", action="store_true")
    for name in ("status", "events", "artifacts", "cancel", "resume"):
        command = sub.add_parser(name)
        command.add_argument("job_id")
    args = parser.parse_args()
    try:
        return asyncio.run(create(args)) if args.command == "create" else query(args)
    except Exception as exc:
        print(f"JOB_COMMAND_FAILED={type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
