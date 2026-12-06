#!/usr/bin/env python3
"""Build the starting repository of the judge-optimization task (./opt start --seed DIR).

  python3 tasks/judge-opt/build_seed.py [--out .build/seed-judge-opt] [--deadline 2026-12-15T13:00Z]
                                        [--max-checkpoints 3]

Contents: judge/ (version 0, Sonnet 5.5 at low effort by default, the configuration of the base-judge
test result), train/ (training bundle with labels), evaluator/ (without the Modal launcher and
tests), TASK.md, eval.sh, PROGRESS.md, setup.sh, .gitignore. The held-out (test) bundle is never
copied: it lives only in the checkpoint scorer's image.
"""
import argparse
import shutil
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

EVAL_SH = """#!/usr/bin/env bash
# Score judge/ on training submissions. Give --out and a subset, e.g.:
#   bash eval.sh --per-sprint 6 --out runs/v0-ps6
#   bash eval.sh --ids ids.txt --out runs/x
# Other options: python3 -m evaluator.evaluate --help
set -e
cd "$(dirname "$0")"
exec python3 -m evaluator.evaluate --bundle train --judge judge --cache .cache/evals --no-llm-audit "$@"
"""
SETUP_SH = "#!/usr/bin/env bash\n# Run on every sandbox start. Put installs here.\nset -e\n"
GITIGNORE = ".cache/\nruns/\n__pycache__/\n*.pyc\n"
PROGRESS = "# Progress\n\nNothing yet. Start with TASK.md.\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / ".build/seed-judge-opt"))
    ap.add_argument("--train", default=str(REPO / ".build/train_bundle"))
    ap.add_argument("--deadline", default="2026-12-15T13:00Z")
    ap.add_argument("--max-checkpoints", type=int, default=3)
    a = ap.parse_args()
    out, train = Path(a.out), Path(a.train)
    if (Path(a.out).resolve() / ".git").exists():
        raise SystemExit(f"{out} looks like a live repo; refusing to overwrite")
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)

    shutil.copytree(REPO / "judge", out / "judge", ignore=shutil.ignore_patterns("__pycache__"))
    run = (out / "judge/run").read_text()
    old = 'if os.environ.get("JUDGE_EFFORT"):\n        cmd += ["--effort", os.environ["JUDGE_EFFORT"]]'
    assert old in run, "judge/run changed: update build_seed.py"
    run = run.replace(old, 'cmd += ["--effort", os.environ.get("JUDGE_EFFORT", "low")]')
    run = run.replace("JUDGE_EFFORT (default: the model's default)", "JUDGE_EFFORT (default low)")
    (out / "judge/run").write_text(run)
    (out / "judge/run").chmod(0o755)

    shutil.copytree(REPO / "evaluator", out / "evaluator",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "tests", "modal_run.py"))
    (out / "evaluator/shim/claude").chmod(0o755)
    shutil.copytree(train, out / "train")
    assert not (out / "train").samefile(REPO / ".build/test_bundle")

    deadline = datetime.fromisoformat(a.deadline.replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M UTC")
    task = ((HERE / "TASK.md").read_text().replace("{{DEADLINE}}", deadline)
            .replace("{{MAX_CHECKPOINTS}}", str(a.max_checkpoints)))
    assert "{{" not in task
    (out / "TASK.md").write_text(task)
    for name, text, mode in (("eval.sh", EVAL_SH, 0o755), ("setup.sh", SETUP_SH, 0o755),
                             (".gitignore", GITIGNORE, 0o644), ("PROGRESS.md", PROGRESS, 0o644)):
        (out / name).write_text(text)
        (out / name).chmod(mode)
    n = sum(1 for _ in (out / "train/submissions").iterdir())
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) / 1e6
    print(f"seed in {out}: {n} training submissions, {size:.1f} MB, deadline {deadline}, "
          f"{a.max_checkpoints} checkpoints")


if __name__ == "__main__":
    main()
