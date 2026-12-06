#!/usr/bin/env python3
"""Rate one research checkpoint with the base judge, several times, and print feedback for the researcher.

  python3 -m evaluator.rate CHECKPOINT_DIR --sprint SLUG [--samples 3] [--env JUDGE_EFFORT=low]

CHECKPOINT_DIR holds submission/report.md (first "# " heading = title), submission/abstract.md and
optionally submission/code/ (not read by the base judge). Writes CHECKPOINT_DIR/rating.json and
CHECKPOINT_DIR/rating/s<k>/ (one evaluator run per sample: traces, cost, audit), and prints a summary
plus every review. Used by the optimizer's runner for `agentctl checkpoint` in research tasks
(task.json "rate_cmd"). Runs as root; each judge runs as the user `agent` (--judge-user).
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                       # /opt/apart in the image: evaluator/, judge/, sprints/
KEYS = ("overall", "impact", "execution", "presentation")


def build_bundle(ckpt, sprint, dest):
    sub = ckpt / "submission"
    report = (sub / "report.md").read_text(errors="replace")
    m = re.search(r"^#\s+(.+)$", report, re.M)
    title = m.group(1).strip() if m else "Untitled"
    abstract = (sub / "abstract.md").read_text(errors="replace").strip() if (sub / "abstract.md").exists() else ""
    sid = ckpt.name
    d = dest / "submissions" / sid
    d.mkdir(parents=True)
    (d / "report.md").write_text(report)
    (d / "meta.md").write_text(f"# {title}\n\n## Summary (by the authors)\n\n{abstract}\n")
    (dest / "sprints" / sprint).mkdir(parents=True)
    shutil.copy(ROOT / "sprints" / sprint / "sprint.md", dest / "sprints" / sprint / "sprint.md")
    (dest / "submissions.jsonl").write_text(json.dumps({"id": sid, "sprint": sprint, "title": title}) + "\n")
    return sid, title, len(report.split()), len(abstract.split())


def run_sample(k, bundle, ckpt, a):
    out = ckpt / "rating" / f"s{k}"
    cmd = [sys.executable, "-m", "evaluator.evaluate", "--bundle", str(bundle), "--judge", str(ROOT / "judge"),
           "--out", str(out), "--cache", a.cache, "--workers", "1", "--no-llm-audit",
           "--reserve-5h", "0.99", "--reserve-week", "0.99", "--env", f"RATING_SAMPLE={k}"]
    cmd += [x for e in a.env for x in ("--env", e)]
    if a.judge_user:
        cmd += ["--judge-user", a.judge_user]
    if a.ledger:
        cmd += ["--ledger", a.ledger]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=1200)
    outs = list((out / "outputs").glob("*.json")) if (out / "outputs").exists() else []
    rec = json.loads(outs[0].read_text()) if outs else None
    return k, rec, p


def mean(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(sum(xs) / len(xs), 2) if xs else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("checkpoint")
    ap.add_argument("--sprint", required=True)
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("--env", action="append", default=[])
    ap.add_argument("--cache", default="/tmp/rating-cache")
    ap.add_argument("--judge-user")
    ap.add_argument("--ledger")
    a = ap.parse_args()
    ckpt = Path(a.checkpoint).resolve()
    if not (ckpt / "submission/report.md").exists():
        print("Not rated: submission/report.md is missing from the checkpoint.")
        return 1
    with tempfile.TemporaryDirectory(prefix="rate-") as tmp:
        os.chmod(tmp, 0o755)
        sid, title, words, abstract_words = build_bundle(ckpt, a.sprint, Path(tmp))
        for p in Path(tmp).rglob("*"):
            os.chmod(p, 0o755 if p.is_dir() else 0o644)
        with cf.ThreadPoolExecutor(a.samples) as ex:
            results = sorted(ex.map(lambda k: run_sample(k, Path(tmp), ckpt, a), range(1, a.samples + 1)),
                             key=lambda r: r[0])
    reviews, cost, errors = [], 0.0, []
    for k, rec, p in results:
        if rec:
            cost += rec.get("cost_usd") or 0
        if rec and rec.get("output") and not rec.get("error"):
            reviews.append(rec["output"])
        else:
            errors.append(f"review {k}: {(rec or {}).get('error') or p.stderr[-300:] or p.stdout[-300:]}")
    rating = {"title": title, "report_words": words, "abstract_words": abstract_words,
              "samples": len(reviews), "cost_usd": round(cost, 4), "errors": errors,
              "mean": {key: mean([r.get(key) for r in reviews]) for key in KEYS},
              "overall_each": [r.get("overall") for r in reviews], "reviews": reviews}
    (ckpt / "rating.json").write_text(json.dumps(rating, indent=1))
    m = rating["mean"]
    lines = [f"Automatic review of \"{title}\" ({len(reviews)} independent reviews by the base judge, "
             f"rubric 1-5 as in the sprint, overall 0-100):",
             f"overall {m['overall']} (each: {rating['overall_each']}) | impact {m['impact']} | "
             f"execution {m['execution']} | presentation {m['presentation']}"]
    if errors:
        lines.append("Problems: " + "; ".join(errors))
    for i, r in enumerate(reviews, 1):
        lines.append(f"\n--- Review {i} (overall {r.get('overall')})")
        for key in ("strengths", "weaknesses", "suggestions"):
            v = r.get(key)
            if v:
                lines.append(f"{key}: " + (" | ".join(map(str, v)) if isinstance(v, list) else str(v)))
        if r.get("rationale"):
            lines.append(f"rationale: {r['rationale']}")
    print("\n".join(lines))
    return 0 if reviews else 1


if __name__ == "__main__":
    sys.exit(main())
