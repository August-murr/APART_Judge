#!/usr/bin/env python3
"""Starting repository of the autonomous-research test task (./opt start --seed DIR).

  python3 tasks/aar-threat/build_seed.py [--out .build/seed-aar-threat] [--deadline 2026-12-07T11:59Z]
"""
import argparse
import shutil
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SPRINT = "threat-intelligence-threat-modelling-2026"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / ".build/seed-aar-threat"))
    ap.add_argument("--deadline", default="2026-12-07T11:59Z")
    a = ap.parse_args()
    out = Path(a.out)
    shutil.rmtree(out, ignore_errors=True)
    (out / "submission/code").mkdir(parents=True)
    deadline = datetime.fromisoformat(a.deadline.replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M UTC")
    task = (HERE / "TASK.md").read_text().replace("{{DEADLINE}}", deadline)
    assert "{{" not in task
    (out / "TASK.md").write_text(task)
    shutil.copy(REPO / "sprints" / SPRINT / "sprint.md", out / "sprint.md")
    (out / "PROGRESS.md").write_text("# Progress\n\nNothing yet. Start with TASK.md and sprint.md.\n")
    (out / "setup.sh").write_text("#!/usr/bin/env bash\n# Run on every sandbox start. Put installs here.\nset -e\n")
    (out / "setup.sh").chmod(0o755)
    (out / ".gitignore").write_text("__pycache__/\n*.pyc\n.cache/\ndata/raw/\n")
    (out / "submission/code/.gitkeep").write_text("")
    print(f"seed in {out}, deadline {deadline}")


if __name__ == "__main__":
    main()
