#!/usr/bin/env python3
"""Run a judge on a bundle of submissions, one at a time and each on its own, then score it.

  python3 -m evaluator.evaluate --bundle .build/test_bundle --judge judge --out runs/<name>
      [--env JUDGE_MODEL=claude-haiku-5-5] [--per-sprint N | --ids FILE] [--workers 4]
      [--reserve-5h 0.60] [--reserve-week 0.20] [--no-llm-audit]

For each submission the judge gets a fresh temporary directory holding only that submission
(report.md, meta.md, sprint.md) and its own copy of the judge code, and is run as
`judge/run SUBMISSION_DIR OUT.json`. It can reach Claude only through the shim (shim/claude), which
logs and costs every session and denies web tools. Labels never enter the judge's directory.

Outputs in --out: outputs/<id>.json, sessions/<id>/*.jsonl, metrics.json, cost.json, audit.json,
report.md. Per-submission results are cached by (judge code + env, submission), so a stopped run
resumes and an unchanged judge is never re-run.
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import audit, metrics, traces

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SHIM_DIR = HERE / "shim"
ENV_FILE = REPO / "optimizer/.env"
RUBRIC_KEYS = ("impact", "execution", "presentation")


# ---------------------------------------------------------------- setup

def plan_token():
    tok = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")
    if tok:
        return tok
    # Inside an optimizer task Claude Code keeps its token out of the agent's commands; the runner
    # leaves it in a file instead.
    f = os.environ.get("APART_CLAUDE_TOKEN_FILE")
    if f and Path(f).exists() and Path(f).read_text().strip():
        return Path(f).read_text().strip()
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            if line.startswith("CLAUDE_CODE_OAUTH_TOKEN=") and line.split("=", 1)[1].strip():
                return line.split("=", 1)[1].strip()
    sys.exit("no CLAUDE_CODE_OAUTH_TOKEN (environment or optimizer/.env)")


def real_claude():
    for d in os.environ.get("PATH", "").split(os.pathsep):
        p = Path(d) / "claude"
        if p.is_file() and os.access(p, os.X_OK) and p.resolve().parent != SHIM_DIR and "eval-shim-" not in str(p):
            return str(p)
    sys.exit("claude CLI not found")


def prepare_shim():
    """An executable copy of the shim on local disk. Some storage (a Modal volume) drops the executable
    bit, and a shim that isn't executable would be skipped on PATH: judges would reach Claude unlogged."""
    d = Path(tempfile.mkdtemp(prefix="eval-shim-"))
    shutil.copy(SHIM_DIR / "claude", d / "claude")
    os.chmod(d / "claude", 0o755)
    os.chmod(d, 0o755)
    return d


def judge_files(judge):
    out = {}
    for p in sorted(Path(judge).rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            try:
                out[str(p.relative_to(judge))] = p.read_text()
            except UnicodeDecodeError:
                out[str(p.relative_to(judge))] = p.read_bytes().hex()
    return out


def judge_hash(files, env):
    h = hashlib.sha256()
    for k, v in sorted(files.items()):
        h.update(k.encode() + b"\0" + v.encode() + b"\0")
    h.update(json.dumps(sorted(env.items())).encode())
    return h.hexdigest()[:16]


def load_bundle(bundle):
    subs = [json.loads(l) for l in (bundle / "submissions.jsonl").read_text().splitlines() if l.strip()]
    labels = {}
    lab = bundle / "labels.jsonl"
    if lab.exists():
        for l in lab.read_text().splitlines():
            if l.strip():
                d = json.loads(l)
                labels[d["id"]] = d
    return subs, labels


def pick(subs, labels, per_sprint, ids, seed="eval-subset-v1"):
    if ids:
        want = set(ids)
        return [s for s in subs if s["id"] in want]
    if not per_sprint:
        return subs
    import random
    out = []
    for sprint in sorted({s["sprint"] for s in subs}):
        ss = sorted((s for s in subs if s["sprint"] == sprint), key=lambda s: s["id"])
        rng = random.Random(f"{seed}/{sprint}")
        win = [s for s in ss if labels.get(s["id"], {}).get("winner")]
        rest = [s for s in ss if not labels.get(s["id"], {}).get("winner")]
        nw = min(len(win), max(1, round(per_sprint * len(win) / max(1, len(ss)))))
        out += rng.sample(win, nw) + rng.sample(rest, min(len(rest), per_sprint - nw))
    return out


# ---------------------------------------------------------------- one submission

def validate(out):
    if not isinstance(out, dict):
        return "not a JSON object"
    try:
        o = float(out.get("overall"))
    except (TypeError, ValueError):
        return "overall missing or not a number"
    if not 0 <= o <= 100:
        return "overall outside 0-100"
    for k in RUBRIC_KEYS:
        try:
            v = float(out.get(k))
        except (TypeError, ValueError):
            return f"{k} missing or not a number"
        if not 1 <= v <= 5:
            return f"{k} outside 1-5"
    return None


def run_one(sub, bundle, judge, jenv, ctx):
    sid = sub["id"]
    sess_dir = ctx["cache"] / "sessions" / sid  # kept with the cache, so reports can re-price from traces
    if sess_dir.exists():
        shutil.rmtree(sess_dir)
    with tempfile.TemporaryDirectory(prefix="judge-") as tmp:
        tmp = Path(tmp)
        sd, wd, jd, cfg = tmp / "submission", tmp / "work", tmp / "judge", tmp / "cfg"
        sd.mkdir(); wd.mkdir(); cfg.mkdir()
        src = bundle / "submissions" / sid
        shutil.copy(src / "report.md", sd / "report.md")
        shutil.copy(src / "meta.md", sd / "meta.md")
        shutil.copy(bundle / "sprints" / sub["sprint"] / "sprint.md", sd / "sprint.md")
        shutil.copytree(judge, jd, ignore=shutil.ignore_patterns("__pycache__"))
        if (jd / "run").is_file():
            os.chmod(jd / "run", 0o755)  # the contract's entry point, whatever storage did to its mode
        (cfg / "settings.json").write_text(json.dumps({"permissions": {"deny": ["WebSearch", "WebFetch"]}}))
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("ANTHROPIC_", "CLAUDE", "MODAL_", "TELEGRAM_", "EVAL_"))}
        env.update(jenv)
        env.update(PATH=f"{ctx['shim']}{os.pathsep}{os.environ.get('PATH', '')}",
                   CLAUDE_CODE_OAUTH_TOKEN=ctx["token"], EVAL_REAL_CLAUDE=ctx["real"],
                   EVAL_SESSION_DIR=str(sess_dir), EVAL_CLAUDE_CONFIG=str(cfg), HOME=str(tmp))
        out_path = tmp / "out.json"
        user = ctx.get("user")
        if user:  # the judge runs unprivileged: it can write only its own directory and session log
            sess_dir.mkdir(parents=True, exist_ok=True)
            for p in [tmp, sess_dir, *tmp.rglob("*")]:
                os.chown(p, user.pw_uid, user.pw_gid)
            env.update(USER=user.pw_name, LOGNAME=user.pw_name)
        start = time.time()
        try:
            r = subprocess.run([str(jd / "run"), str(sd), str(out_path)], cwd=wd, env=env, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=ctx["timeout"],
                               **({"user": user.pw_uid, "group": user.pw_gid, "extra_groups": []} if user else {}))
            rc, stderr = r.returncode, r.stderr[-2000:]
        except subprocess.TimeoutExpired as e:
            rc, stderr = "timeout", str(e)[-500:]
        wall = time.time() - start
        out, err = None, None
        if out_path.exists():
            try:
                out = json.loads(out_path.read_text())
            except ValueError as e:
                err = f"OUT.json is not JSON: {e}"
        err = err or (validate(out) if out is not None else f"no OUT.json (exit {rc})")
        roots = [str(tmp) + "/"]  # its own directory only: other judges' submissions sit in /tmp too
        # Claude Code's own session files (the conversation as Claude Code stored it)
        for f in (cfg / "projects").rglob("*.jsonl") if (cfg / "projects").exists() else []:
            dest = sess_dir / "claude_code" / f.relative_to(cfg / "projects")
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, dest)
    sessions = []
    for f in sorted(sess_dir.glob("*.jsonl")) if sess_dir.exists() else []:
        s = traces.summarize(traces.read_events(f))
        s["trace"] = str(f)
        s["findings"] = audit.audit_session(s, roots)
        sessions.append(s)
    findings = [f for s in sessions for f in s["findings"]]
    if out is not None and not sessions:  # a review with no logged Claude session: shim bypassed, or no Claude
        findings.append({"level": "warn", "rule": "no-logged-session",
                         "detail": "the judge wrote OUT.json but no Claude session was logged"})
    rec = {
        "id": sid, "sprint": sub["sprint"], "judge_hash": ctx["hash"], "exit": rc, "error": err,
        "stderr": stderr if err else "", "output": out, "wall_s": round(wall, 1),
        "cost_usd": round(sum(s["cost_usd"] or 0 for s in sessions), 6),
        "cc_cost_usd": round(sum(s["cc_cost_usd"] or 0 for s in sessions), 6),
        "unpriced_sessions": sum(s["cost_usd"] is None for s in sessions),
        "n_sessions": len(sessions),
        "findings": findings,
        "sessions": [{k: v for k, v in s.items() if k not in ("texts",)} for s in sessions],
        "rate": next((s["rate"] for s in reversed(sessions) if s.get("rate")), None),
        "finished_at": time.time(),
    }
    return rec


def reprice(rec):
    """Recompute session costs from the saved traces, so price-table fixes apply to cached results too."""
    for x in rec["sessions"]:
        if Path(x["trace"]).exists():
            s = traces.summarize(traces.read_events(x["trace"]))
            x.update(cost_usd=s["cost_usd"], cc_cost_usd=s["cc_cost_usd"], models=s["models"])
    rec["cost_usd"] = round(sum(x["cost_usd"] or 0 for x in rec["sessions"]), 6)
    rec["cc_cost_usd"] = round(sum(x["cc_cost_usd"] or 0 for x in rec["sessions"]), 6)
    rec["unpriced_sessions"] = sum(x["cost_usd"] is None for x in rec["sessions"])


# ---------------------------------------------------------------- budget guard

class Budget:
    def __init__(self, reserve, usage_file):
        self.reserve, self.usage_file = reserve, usage_file
        self.lock = threading.Lock()
        self.first = self.last = None
        self.stopped = None
        self.blocking = None  # (window name, reset time) when a pause point stopped the run

    def update(self, rate):
        if not rate:
            return
        with self.lock:
            self.first = self.first or rate
            self.last = rate
            if self.usage_file:
                Path(self.usage_file).write_text(json.dumps({"at": time.time(), **rate}))
            if rate.get("status") == "rejected":
                self.stopped = "plan limit reached"
            if rate.get("overage"):
                self.stopped = "paid overage started"
            for name, limit in self.reserve.items():
                w = rate.get(name)
                if w and w["utilization"] >= limit:
                    self.stopped = f"{name} usage {w['utilization']:.0%} reached pause point {limit:.0%}"
                    self.blocking = (name, w.get("resets_at"))


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--judge", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--env", action="append", default=[], help="KEY=VALUE passed to the judge (part of the cache key)")
    ap.add_argument("--per-sprint", type=int, default=0, help="stratified subset: N submissions per sprint")
    ap.add_argument("--ids", help="file with one submission id per line")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=1200)
    # Pause points. Inside an optimizer task the runner's own (OPT_RESERVE) are the default.
    opt_reserve = json.loads(os.environ.get("OPT_RESERVE") or "{}")
    ap.add_argument("--reserve-5h", type=float, default=opt_reserve.get("five_hour", 0.60))
    ap.add_argument("--reserve-week", type=float, default=opt_reserve.get("seven_day", 0.20))
    ap.add_argument("--ledger", default=os.environ.get("APART_LEDGER"),
                    help="append the token use of every judged submission here (an optimizer task's cost ledger)")
    ap.add_argument("--usage-file", help="write the latest plan usage here (the optimizer's runner reads it)")
    ap.add_argument("--cache", default=str(REPO / "runs/cache"))
    ap.add_argument("--compute-usd-per-hour", type=float, default=0.0,
                    help="price of the machine running the judges (e.g. a Modal sandbox); 0 for the Codespace")
    ap.add_argument("--no-llm-audit", action="store_true")
    ap.add_argument("--judge-user", help="run each judge as this (unprivileged) user; the evaluator runs as root")
    ap.add_argument("--state-file", help="write the run's state here (running, paused + resume_at, limited, done); "
                    "for a scheduler that restarts the run after a usage reset. Sandbox time adds up across restarts.")
    ap.add_argument("--wait-for-reset", action="store_true",
                    help="when the 5-hour pause point stops the run, sleep until that window resets and go on")
    args = ap.parse_args()

    bundle, judge, out = (Path(x).resolve() for x in (args.bundle, args.judge, args.out))
    jenv = dict(e.split("=", 1) for e in args.env)
    files = judge_files(judge)
    code_findings = audit.audit_judge_code(files)
    if any(f["level"] == "invalid" for f in code_findings):
        sys.exit(f"judge code fails the audit: {code_findings}")
    jhash = judge_hash(files, jenv)
    subs, labels = load_bundle(bundle)
    ids = Path(args.ids).read_text().split() if args.ids else None
    subs = pick(subs, labels, args.per_sprint, ids)
    out.mkdir(parents=True, exist_ok=True)
    (out / "outputs").mkdir(exist_ok=True)
    cache = Path(args.cache).resolve() / jhash  # absolute: the shim writes traces from the judge's own directory
    cache.mkdir(parents=True, exist_ok=True)
    ctx = {"out": out, "cache": cache, "token": plan_token(), "real": real_claude(), "timeout": args.timeout,
           "hash": jhash, "shim": prepare_shim()}
    if args.judge_user:
        import pwd
        ctx["user"] = pwd.getpwnam(args.judge_user)
    shutil.rmtree(out / "judge", ignore_errors=True)  # the exact judge code this run used
    shutil.copytree(judge, out / "judge", ignore=shutil.ignore_patterns("__pycache__"))
    budget = Budget({"five_hour": args.reserve_5h, "seven_day": args.reserve_week}, args.usage_file)
    (out / "run.json").write_text(json.dumps({"bundle": str(bundle), "judge": str(judge), "judge_hash": jhash,
                                               "env": jenv, "n": len(subs), "started": time.time()}, indent=1))
    print(f"judge {jhash}: {len(subs)} submissions, {args.workers} workers", flush=True)

    records, todo = {}, []
    for s in subs:
        c = cache / f"{s['id']}.json"
        if c.exists():
            rec = json.loads(c.read_text())
            if not rec.get("error"):  # failures are retried
                records[s["id"]] = rec
                continue
        todo.append(s)
    print(f"{len(records)} cached, {len(todo)} to run", flush=True)

    t0, slept = time.time(), 0.0
    state_file = Path(args.state_file) if args.state_file else None
    prev = json.loads(state_file.read_text()) if state_file and state_file.exists() else {}
    prev_seconds = prev.get("sandbox_seconds", 0.0)  # earlier runs of this evaluation (before restarts)

    def save_state(status, **kw):
        if state_file:
            st = {"status": status, "updated_at": time.time(), "done": len(records), "total": len(subs),
                  "sandbox_seconds": round(prev_seconds + time.time() - t0, 1), "starts": prev.get("starts", 0) + 1, **kw}
            tmp = state_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(st, indent=1))
            os.replace(tmp, state_file)

    save_state("running")
    lock = threading.Lock()

    def work(s):
        if budget.stopped:
            return None
        rec = run_one(s, bundle, judge, jenv, ctx)
        budget.update(rec["rate"])
        with lock:
            if args.ledger:
                models = {}
                for x in rec["sessions"]:
                    for m, u in (x.get("models") or {}).items():
                        t = models.setdefault(m, {})
                        for k, v in u.items():
                            t[k] = t.get(k, 0) + (v or 0)
                with open(args.ledger, "a") as f:
                    f.write(json.dumps({"at": time.time(), "id": s["id"], "judge_hash": jhash, "models": models}) + "\n")
            (cache / f"{s['id']}.json").write_text(json.dumps(rec))
            records[s["id"]] = rec
            done = len(records)
        flag = " INVALID" if any(f["level"] == "invalid" for f in rec["findings"]) else ""
        print(f"[{done}/{len(subs)}] {s['id']} overall={(rec['output'] or {}).get('overall')} "
              f"${rec['cost_usd']:.4f} {rec['wall_s']}s{' ERROR ' + rec['error'] if rec['error'] else ''}{flag}",
              flush=True)
        return rec

    while True:
        with cf.ThreadPoolExecutor(args.workers) as ex:
            list(ex.map(work, todo))
        todo = [s for s in todo if s["id"] not in records]
        if not (todo and budget.stopped and args.wait_for_reset and budget.blocking
                and budget.blocking[0] == "five_hour" and budget.blocking[1]):
            break
        resume = float(budget.blocking[1]) + 120
        print(f"{budget.stopped}; sleeping until {time.strftime('%H:%M UTC', time.gmtime(resume))}", flush=True)
        pause = max(0, resume - time.time())
        time.sleep(pause)
        slept += pause
        budget.stopped = budget.blocking = None
    wall = time.time() - t0 - slept  # time spent judging, without waits for a usage reset
    if state_file:  # compute is billed for every sandbox run of this evaluation, so count them all
        wall = prev_seconds + time.time() - t0

    for sid, rec in records.items():
        reprice(rec)
        (out / "outputs" / f"{sid}.json").write_text(json.dumps(rec, indent=1))
    complete = len(records) == len(subs)
    write_reports(out, subs, labels, records, budget, wall, args, complete, code_findings, jhash, jenv)
    write_readable(out, subs, labels, records)
    complete = len(records) == len(subs)
    if not args.no_llm_audit and records and (complete or not state_file):  # with restarts: once, at the end
        from . import audit_llm
        audit_llm.run(out, [records[s["id"]] for s in subs if s["id"] in records], ctx)
    print((out / "report.md").read_text())
    if complete:
        save_state("done")
    elif budget.stopped and budget.blocking:
        save_state("paused", reason=budget.stopped, resume_at=float(budget.blocking[1]) if budget.blocking[1] else None)
    elif budget.stopped and "overage" in budget.stopped:
        save_state("stalled", reason=budget.stopped)  # never spend money: a person decides
    elif budget.stopped:
        save_state("limited", reason=budget.stopped)  # plan refused requests; the scheduler retries later
    else:
        save_state("crashed", reason=f"{len(subs) - len(records)} submissions failed to record")
    if budget.stopped:
        print(f"STOPPED EARLY: {budget.stopped}. Re-run the same command after the reset to finish.")


def write_readable(out, subs, labels, records):
    """ranked.md (all judged submissions, highest score first) and judgements/<id>.md, for people.
    Judgement files hold only what the judge wrote; labels appear only in ranked.md and metrics."""
    jd = out / "judgements"
    jd.mkdir(exist_ok=True)
    rows = []
    for s in subs:
        rec = records.get(s["id"])
        if not rec:
            continue
        o, lab = rec["output"] or {}, labels.get(s["id"], {})
        title = lab.get("title") or s["id"]
        rows.append((o.get("overall", -1) if not rec["error"] else -1, s, rec, lab, title))
        L = [f"# {title}", "", f"- id: {s['id']} | sprint: {s['sprint']}",
             f"- cost: ${rec['cost_usd']:.4f} | time: {rec['wall_s']}s | sessions: {rec['n_sessions']}"]
        if rec["error"]:
            L += [f"- ERROR: {rec['error']}", "", "```", rec.get("stderr", ""), "```"]
        else:
            L += [f"- **overall {o.get('overall')}** | impact {o.get('impact')} | execution {o.get('execution')} | "
                  f"presentation {o.get('presentation')}", "", "## Rationale", "", str(o.get("rationale", ""))]
            for k in ("strengths", "weaknesses", "suggestions"):
                L += ["", f"## {k.title()}", ""] + [f"- {x}" for x in o.get(k) or []]
        (jd / f"{s['id']}.md").write_text("\n".join(L) + "\n")
    rows.sort(key=lambda r: -float(r[0]))
    L = ["# Submissions ranked by the judge's overall score", "",
         "Ranked across all sprints in this run. Labels are added after judging; the judge never saw them.", "",
         "| # | overall | impact | exec | pres | title | sprint | winner (label) | id |", "|---|---|---|---|---|---|---|---|---|"]
    out_rows = []
    for i, (score, s, rec, lab, title) in enumerate(rows, 1):
        o = rec["output"] or {}
        win = lab.get("winner")
        win_txt = "" if not lab else (f"yes (rank {lab.get('rank')})" if win else "no")
        L.append(f"| {i} | {'ERROR' if rec['error'] else o.get('overall')} | {o.get('impact', '')} | "
                 f"{o.get('execution', '')} | {o.get('presentation', '')} | {title} | {s['sprint']} | {win_txt} | {s['id']} |")
        out_rows.append({"rank": i, "id": s["id"], "sprint": s["sprint"], "title": title, "score": score,
                         "winner": win, "label_rank": lab.get("rank"), "error": rec["error"]})
    (out / "ranked.md").write_text("\n".join(L) + "\n")
    (out / "ranked.json").write_text(json.dumps(out_rows, indent=1))


def write_reports(out, subs, labels, records, budget, wall, args, complete, code_findings, jhash, jenv):
    rows, failed = [], []
    for s in subs:
        rec = records.get(s["id"])
        if not rec:
            continue
        lab = labels.get(s["id"], {})
        if rec["error"]:
            failed.append(s["id"])
            score = -1.0  # a failed judgement ranks last
        else:
            score = float(rec["output"]["overall"])
        rows.append({"sprint": s["sprint"], "score": score, "winner": lab.get("winner", False)})
    m = metrics.evaluate(rows) if labels else None
    recs = list(records.values())
    sess = [x for r in recs for x in r["sessions"]]
    by_model = {}
    for x in sess:
        for model, u in x["models"].items():
            d = by_model.setdefault(model, {"sessions": 0, "inputTokens": 0, "outputTokens": 0,
                                            "cacheReadInputTokens": 0, "cacheCreationInputTokens": 0})
            d["sessions"] += 1
            for k in u:
                if k in d:
                    d[k] += u[k]
    claude_usd = sum(r["cost_usd"] for r in recs)
    compute_usd = args.compute_usd_per_hour * wall / 3600
    cost = {
        "submissions_judged": len(recs),
        "claude_api_equivalent_usd": round(claude_usd, 4),
        "claude_code_reported_usd": round(sum(r["cc_cost_usd"] for r in recs), 4),
        "compute_usd": round(compute_usd, 4),
        "total_usd": round(claude_usd + compute_usd, 4),
        "usd_per_submission": round((claude_usd + compute_usd) / max(1, len(recs)), 5),
        "sessions": len(sess), "unpriced_sessions": sum(r["unpriced_sessions"] for r in recs),
        "judge_seconds_mean": round(sum(r["wall_s"] for r in recs) / max(1, len(recs)), 1),
        "run_wall_seconds": round(wall, 1),
        "by_model": by_model,
        "plan_usage_first": budget.first, "plan_usage_last": budget.last,
    }
    findings = [dict(f, id=r["id"]) for r in recs for f in r["findings"]]
    invalid = [f for f in findings if f["level"] == "invalid"]
    aud = {"valid": not invalid, "invalid": invalid, "warn": [f for f in findings if f["level"] == "warn"],
           "judge_code": code_findings}
    (out / "metrics.json").write_text(json.dumps({"complete": complete, "failed": failed, **(m or {})}, indent=1))
    (out / "cost.json").write_text(json.dumps(cost, indent=1))
    (out / "audit.json").write_text(json.dumps(aud, indent=1))

    L = [f"# Evaluation: judge {jhash} {json.dumps(jenv) if jenv else ''}", "",
         f"- Submissions judged: {len(recs)} of {len(subs)}{'' if complete else ' (INCOMPLETE)'}; failed: {len(failed)}",
         f"- Leak audit (deterministic): {'clean' if not invalid else f'INVALID ({len(invalid)} findings)'}, "
         f"{len(aud['warn'])} warnings"]
    if m and m["auc"] is not None:
        lo, hi = m["auc_ci95"]
        L += [f"- **Winner AUC: {m['auc']:.3f}** (95% CI {lo:.3f}–{hi:.3f}; 0.5 = chance) over {m['sprints']} sprints",
              f"- Winners' mean percentile: {m['winner_percentile']:.3f} (0 = top, 0.5 = chance); "
              f"winners in each sprint's top-k: {m['hits_at_k']} (chance {m['expected_hits']})"]
    L += [f"- Cost: ${cost['total_usd']:.2f} total, ${cost['usd_per_submission']:.4f} per submission "
          f"(Claude, API-equivalent ${cost['claude_api_equivalent_usd']:.2f}; Claude Code reports "
          f"${cost['claude_code_reported_usd']:.2f}; compute ${cost['compute_usd']:.2f})",
          f"- Time: {cost['judge_seconds_mean']}s per submission, run {cost['run_wall_seconds']}s"]
    f, l = budget.first, budget.last
    if f and l:
        L.append("- Plan usage during the run: " + ", ".join(
            f"{n} {f[n]['utilization']:.0%} → {l[n]['utilization']:.0%}" for n in ("five_hour", "seven_day")
            if n in f and n in l))
    if m:
        L += ["", "| sprint | n | winners | AUC | winner ranks |", "|---|---|---|---|---|"]
        for s, pm in m["per_sprint"].items():
            L.append(f"| {s[:45]} | {pm['n']} | {pm['winners']} | "
                     f"{'–' if pm['auc'] is None else f'{pm['auc']:.2f}'} | {pm['winner_ranks']} |")
    main_model = jenv.get("JUDGE_MODEL")
    fallback = sorted({r["id"] for r in recs for x in r["sessions"] if main_model and
                       any(mm != main_model for mm in x["models"])})
    if fallback:
        L.append(f"- Other models served part of {len(fallback)} submissions (refusal fallback or subagents): "
                 + ", ".join(fallback))
    if cost["unpriced_sessions"]:
        L.append(f"- WARNING: {cost['unpriced_sessions']} sessions used a model missing from prices.py")
    (out / "report.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
