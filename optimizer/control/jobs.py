"""Batch jobs: a command in a sandbox that stops at the plan's pause point and is started again by the tick.

Unlike a task there is no Claude conversation to keep: the job's own command saves its progress on the
volume and writes a state file there (status running | paused + resume_at | limited | done | stalled |
crashed, same meaning as a task's run.json). While it waits for a usage reset no sandbox runs, so
waiting costs nothing. Used for long judge evaluations (evaluator/modal_run.py).

Dict record `job:<name>`: desired, image_id, cmd, cpu, memory, timeout, state_path, sandbox_id,
auto_starts, changed_at. Sandboxes carry the tag job=<name>.
"""
import json
import time

import modal

from . import image as names
from . import sandbox as sbx


def get(name):
    return sbx.state().get(f"job:{name}")


def put(name, job):
    sbx.state()[f"job:{name}"] = job


def all_jobs():
    return {k[4:]: j for k, j in sbx.state().items() if k.startswith("job:")}


def job_state(job):
    raw = _read(job["state_path"])
    try:
        return json.loads(raw) if raw else {}
    except ValueError:
        return {}


def _read(path):
    try:
        return b"".join(names.volume().read_file(path))
    except (FileNotFoundError, modal.exception.NotFoundError):
        return None


def alive(job):
    sid = job.get("sandbox_id")
    if not sid:
        return None
    try:
        sb = modal.Sandbox.from_id(sid)
        return sb if sb.poll() is None else None
    except modal.exception.NotFoundError:
        return None


def launch(name, job):
    app = modal.App.lookup(names.APP, create_if_missing=True)
    sb = modal.Sandbox.create(
        "bash", "-c", job["cmd"], app=app, image=modal.Image.from_id(job["image_id"]),
        cpu=job.get("cpu", 1), memory=job.get("memory", 2048), timeout=job.get("timeout", 4 * 3600),
        secrets=[modal.Secret.from_name(names.CLAUDE_SECRET)],
        volumes={"/vol": names.volume()}, tags={"job": name})
    job.update(sandbox_id=sb.object_id, started_at=time.time())
    put(name, job)
    return sb
