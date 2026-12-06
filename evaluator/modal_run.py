#!/usr/bin/env python3
"""Run the evaluator on Modal as a batch job that sleeps for free between usage windows.

  PY=optimizer/.venv/bin/python
  $PY evaluator/modal_run.py start NAME [--bundle .build/test_bundle] [--sample 10 | --sample 0 (all)]
                                         [--env JUDGE_MODEL=claude-sonnet-5-5 --env JUDGE_EFFORT=low]
  $PY evaluator/modal_run.py status [NAME]
  $PY evaluator/modal_run.py fetch NAME          # copy results to runs/modal/NAME/
  $PY evaluator/modal_run.py stop NAME
  $PY evaluator/modal_run.py eval-image OUT.json [--bundle .build/test_bundle] [--sample 0]
        # image + command for scoring an optimizer task's checkpoints: ./opt start ... --eval-image OUT.json

How it runs:
- `start` picks the submissions (seeded; the seed is saved), builds an image holding them, the
  evaluator and the judge, registers job NAME (optimizer/control/jobs.py) and launches its first sandbox.
- The evaluator runs as root; each judge runs as the unprivileged user `agent`; the labels file is
  readable by root only.
- At the 5-hour (or weekly) pause point the evaluator writes state.json (paused, resume_at) and the
  sandbox exits. The optimizer's tick (every 5 minutes, already deployed) starts a new sandbox after the
  reset. Finished judgements are cached on the volume, so nothing is judged twice. No sandbox runs while
  it waits, so waiting costs nothing.
- Output: volume apart-optimizer-data, folder _judge-tests/NAME/ (the underscore keeps it apart from
  optimizer tasks, whose names start with a letter or digit).
"""
import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "optimizer"))
CPU, MEMORY_MB = 2, 4096
# Modal sandbox price for that size: 2 cores x $0.142/h + 4 GiB x $0.024/h (3x list, non-preemptible)
USD_PER_HOUR = 0.38


def load_env():
    """Modal tokens from optimizer/.env, before modal is imported. Values are never printed."""
    for line in (REPO / "optimizer/.env").read_text().splitlines():
        m = re.match(r"^(MODAL_TOKEN_ID|MODAL_TOKEN_SECRET)=(.*)$", line.strip())
        if m and m.group(2).strip():
            os.environ[m.group(1)] = m.group(2).strip()


def mini_bundle(src, ids, dest):
    subs = [json.loads(l) for l in (src / "submissions.jsonl").read_text().splitlines() if l.strip()]
    subs = [s for s in subs if s["id"] in ids]
    (dest / "submissions").mkdir(parents=True)
    (dest / "submissions.jsonl").write_text("".join(json.dumps(s) + "\n" for s in subs))
    for s in subs:
        shutil.copytree(src / "submissions" / s["id"], dest / "submissions" / s["id"])
        if not (dest / "sprints" / s["sprint"]).exists():
            shutil.copytree(src / "sprints" / s["sprint"], dest / "sprints" / s["sprint"])
    labels = [l for l in (src / "labels.jsonl").read_text().splitlines() if l.strip() and json.loads(l)["id"] in ids]
    (dest / "labels.jsonl").write_text("\n".join(labels) + "\n")
    return subs


def utc(ts):
    return time.strftime("%a %H:%M UTC", time.gmtime(ts)) if ts else "-"


def select(a):
    src = Path(a.bundle)
    all_ids = sorted(json.loads(l)["id"] for l in (src / "submissions.jsonl").read_text().splitlines() if l.strip())
    seed = a.seed if a.seed is not None else int(time.time())
    ids = set(random.Random(seed).sample(all_ids, a.sample)) if a.sample else set(all_ids)
    print(f"seed {seed}: {len(ids)} of {len(all_ids)} submissions from {src.name}", flush=True)
    return src, seed, ids


def build(modal, names, src, ids, judge=True):
    """Image with the evaluator, the chosen submissions (labels root-only) and, if asked, the judge."""
    with tempfile.TemporaryDirectory() as tmp:
        b = Path(tmp) / "bundle"
        mini_bundle(src, ids, b)
        img = names.base_image().add_local_dir(str(REPO / "evaluator"), "/opt/apart/evaluator", copy=True,
                                               ignore=["__pycache__", "*.pyc", "tests"])
        if judge:
            img = img.add_local_dir(str(REPO / "judge"), "/opt/apart/judge", copy=True, ignore=["__pycache__"])
        img = (img.add_local_dir(str(b), "/opt/apart/bundle", copy=True)
               .run_commands("chmod 755 /opt/apart/evaluator/shim/claude" + (" /opt/apart/judge/run" if judge else ""),
                             "chmod 600 /opt/apart/bundle/labels.jsonl && chown root:root /opt/apart/bundle/labels.jsonl"))
        app = modal.App.lookup(names.APP, create_if_missing=True)
        with modal.enable_output():
            return img.build(app)


def cmd_eval_image(a, modal, names, jobs):
    """Scores one checkpoint: its files are in /out/checkpoint/, results go to /out (control/jobs.py)."""
    src, seed, ids = select(a)
    sel = json.dumps({"seed": seed, "sample": a.sample, "source_bundle": src.name, "n": len(ids)})
    cmd = (f"export PATH=/usr/local/bin:$PATH; echo '{sel}' > /out/selection.json; "
           f"rm -rf /opt/apart/judge && cp -r /out/checkpoint/judge /opt/apart/judge && chmod -R a+rX /opt/apart/judge && chmod 755 /opt/apart/judge/run "
           f"|| exit 1; cd /opt/apart && python3 -m evaluator.evaluate --bundle bundle --judge judge --out /out "
           f"--cache /out/cache --workers {a.workers} --judge-user agent "
           f"--reserve-5h {a.reserve_5h} --reserve-week {a.reserve_week} "
           f"--compute-usd-per-hour {USD_PER_HOUR} --state-file /out/state.json; rc=$?; sync /out; exit $rc")
    img = build(modal, names, src, ids, judge=False)
    spec = {"image_id": img.object_id, "cmd": cmd, "cpu": CPU, "memory": MEMORY_MB, "timeout": 4 * 3600,
            "selection": json.loads(sel), "built_at": time.time()}
    Path(a.name).write_text(json.dumps(spec, indent=1))
    print(f"wrote {a.name}: image {img.object_id}, {len(ids)} submissions")


def cmd_start(a, modal, names, jobs):
    if (jobs.get(a.name) or {}).get("desired") == "running":
        sys.exit(f"job {a.name} is already running; see: status {a.name}")
    src, seed, ids = select(a)

    out = f"/vol/_judge-tests/{a.name}"
    env_args = " ".join(f"--env {e}" for e in a.env)
    sel = json.dumps({"seed": seed, "sample": a.sample, "source_bundle": src.name, "n": len(ids)})
    cmd = (f"export PATH=/usr/local/bin:$PATH; mkdir -p {out} && echo '{sel}' > {out}/selection.json; "
           f"cd /opt/apart && python3 -m evaluator.evaluate --bundle bundle --judge judge --out {out} "
           f"--cache {out}/cache {env_args} --workers {a.workers} --judge-user agent "
           f"--reserve-5h {a.reserve_5h} --reserve-week {a.reserve_week} "
           f"--compute-usd-per-hour {USD_PER_HOUR} --state-file {out}/state.json; rc=$?; sync; exit $rc")

    img = build(modal, names, src, ids)
    job = {"desired": "running", "image_id": img.object_id, "cmd": cmd, "cpu": CPU, "memory": MEMORY_MB,
           "timeout": 4 * 3600, "state_path": f"_judge-tests/{a.name}/state.json", "auto_starts": [],
           "changed_at": time.time(), "created_at": time.time()}
    sb = jobs.launch(a.name, job)
    print(f"job {a.name}: sandbox {sb.object_id} started. Results: volume {names.VOLUME}:/_judge-tests/{a.name}/")
    print("It stops at the pause point and the tick starts it again after the reset. Check with: status", a.name)
    if a.follow:
        for line in sb.stdout:
            print(line, end="", flush=True)
        sb.wait()
        cmd_status(argparse.Namespace(name=a.name), modal, names, jobs)


def cmd_status(a, modal, names, jobs):
    from control import sandbox as sbx
    items = {a.name: jobs.get(a.name)} if a.name else jobs.all_jobs()
    for name, job in items.items():
        if not job:
            print(f"no job {name}")
            continue
        st = jobs.job_state(job)
        live = jobs.alive(job)
        secs = st.get("sandbox_seconds", 0)
        print(f"{name}: wanted {job.get('desired')} | sandbox {'running ' + live.object_id if live else 'none'} | "
              f"state {st.get('status', 'starting')} {st.get('done', '?')}/{st.get('total', '?')} judged | "
              f"{st.get('starts', 0)} sandbox starts, {secs / 60:.0f} min (~${secs / 3600 * USD_PER_HOUR:.2f})")
        if st.get("status") == "paused":
            print(f"  paused: {st.get('reason')}; restarts after {utc(st.get('resume_at'))}")
        elif st.get("reason"):
            print(f"  {st.get('reason')}")
        if job.get("held_reason"):
            print(f"  held: {job['held_reason']}")
    tick = sbx.state().get("last_tick")
    if tick:
        jobs_txt = "; ".join(f"{k}: {v}" for k, v in tick.items() if k.startswith("job")) or "no job entries"
        print(f"scheduler last ran {int(time.time() - tick['at'])}s ago: {jobs_txt}")


def cmd_fetch(a, modal, names, jobs):
    local = REPO / "runs/modal" / a.name
    local.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "modal", "volume", "get", "--force", names.VOLUME,
                    f"_judge-tests/{a.name}", str(local.parent)], check=False)
    print(f"copied to {local.relative_to(REPO)}")


def cmd_stop(a, modal, names, jobs):
    job = jobs.get(a.name) or sys.exit(f"no job {a.name}")
    job.update(desired="stopped", changed_at=time.time())
    jobs.put(a.name, job)
    live = jobs.alive(job)
    if live:
        live.terminate()
    print(f"job {a.name} stopped{' (sandbox terminated)' if live else ''}; finished judgements stay on the volume")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    s.add_argument("name")
    s.add_argument("--bundle", default=str(REPO / ".build/train_bundle"))
    s.add_argument("--sample", type=int, default=10, help="0 = every submission in the bundle")
    s.add_argument("--seed", type=int)
    s.add_argument("--env", action="append", default=[])
    s.add_argument("--workers", type=int, default=5)
    s.add_argument("--reserve-5h", default="0.60")
    s.add_argument("--reserve-week", default="0.40")
    s.add_argument("--follow", action="store_true", help="stream the first sandbox's output")
    e = sub.add_parser("eval-image")
    e.add_argument("name", metavar="OUT.json")
    e.add_argument("--bundle", default=str(REPO / ".build/test_bundle"))
    e.add_argument("--sample", type=int, default=0, help="0 = every submission in the bundle")
    e.add_argument("--seed", type=int, default=0)
    e.add_argument("--workers", type=int, default=5)
    e.add_argument("--reserve-5h", default="0.60")
    e.add_argument("--reserve-week", default="0.40")
    for n in ("status", "fetch", "stop"):
        p = sub.add_parser(n)
        if n == "status":
            p.add_argument("name", nargs="?")
        else:
            p.add_argument("name")
    a = ap.parse_args()
    if a.cmd != "eval-image" and getattr(a, "name", None) and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", a.name):
        sys.exit("name: a-z, 0-9 and '-'")
    load_env()
    import modal
    from control import image as names
    from control import jobs
    {"start": cmd_start, "status": cmd_status, "fetch": cmd_fetch, "stop": cmd_stop,
     "eval-image": cmd_eval_image}[a.cmd](a, modal, names, jobs)


if __name__ == "__main__":
    main()
