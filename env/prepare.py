#!/usr/bin/env python3
"""Build the judge environment from the APART dataset: a fixed train/test split and two bundles.

  python3 env/prepare.py [--data .data/APART_Sprints_Data] [--out .build]

Outputs (in --out, git-ignored):
  train_bundle/  judge inputs for the train split + labels.jsonl (given to the optimizer)
  test_bundle/   judge inputs for the test split  + labels.jsonl (never given to the optimizer)

Each bundle:
  submissions.jsonl                 {"id", "sprint"} per submission (no labels)
  sprints/<sprint>/sprint.md        the sprint page (winners announcement already removed upstream)
  submissions/<id>/report.md        the submitted report
  submissions/<id>/meta.md          title and the authors' own summary
  labels.jsonl                      rank, awards, reviews, ... (kept apart from the judge inputs)

The split is stored in env/split.json (committed) and reused on every run, so it never changes.
A leak scan fails the build if a judge-visible file looks like it reveals an outcome; reviewed
false positives are listed in env/leak_allow.json.
"""
import argparse
import hashlib
import json
import random
import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SPLIT_FILE = REPO / "env/split.json"
ALLOW_FILE = REPO / "env/leak_allow.json"
SEED = "apart-judge-split-v1"
TRAIN_SHARE = 0.6


def sub_id(slug):
    return "s" + hashlib.sha256(slug.encode()).hexdigest()[:10]


def load(data):
    sel = json.loads((data / "selection.json").read_text())["sprints"]
    index = {}
    for line in (data / "index/all_projects.jsonl").read_text().splitlines():
        p = json.loads(line)
        index[(p["sprint_slug"], p["slug"])] = p
    projects = []
    for sprint, v in sel.items():
        for s in v["selected"]:
            meta = index.get((sprint, s["slug"]), {})
            projects.append(dict(
                id=sub_id(s["slug"]), sprint=sprint, slug=s["slug"], title=s["title"],
                rank=s.get("rank"), awards=s.get("awards") or [], reason=s.get("reason"),
                winner=s.get("rank") is not None,
                summary=meta.get("summary") or "", team=meta.get("team"), authors=meta.get("authors") or [],
                reviews=meta.get("reviews") or [], n_reviews=meta.get("n_reviews", len(meta.get("reviews") or [])),
            ))
    return projects


def make_split(projects):
    """Per sprint: winners 60/40 (rounded up for train), the rest 60/40."""
    split = {}
    by_sprint = {}
    for p in projects:
        by_sprint.setdefault(p["sprint"], []).append(p)
    for sprint, ps in sorted(by_sprint.items()):
        rng = random.Random(f"{SEED}/{sprint}")
        for group in ([p for p in ps if p["winner"]], [p for p in ps if not p["winner"]]):
            group = sorted(group, key=lambda p: p["id"])
            rng.shuffle(group)
            n_train = -(-len(group) * 3 // 5) if group and group[0]["winner"] else round(len(group) * TRAIN_SHARE)
            for i, p in enumerate(group):
                split[p["id"]] = "train" if i < n_train else "test"
    return split


# ---------------------------------------------------------------- leak scan

NEAR = r"(apart|hackathon|sprint|judges?|prize|award)"
PATTERNS = [
    ("placement", re.compile(r"\b(1st|2nd|3rd|4th|5th|first|second|third|fourth|fifth)[ -]place\b", re.I)),
    ("won", re.compile(r"\b(won|winning|winner|winners|awarded|honou?rable mention|runner[- ]up)\b", re.I)),
    ("project-url", re.compile(r"apartresearch\.com/(sprints/)?projects?/", re.I)),
]


def scan_text(text):
    hits = []
    for name, pat in PATTERNS:
        for m in pat.finditer(text):
            ctx = text[max(0, m.start() - 160): m.end() + 160]
            if name == "project-url" or re.search(NEAR, ctx, re.I):
                hits.append((name, " ".join(ctx.split())))
    return hits


def hit_key(path, ctx):
    return hashlib.sha256(f"{path}|{ctx}".encode()).hexdigest()[:16]


# ---------------------------------------------------------------- build

def write_bundle(out, split_name, projects, split, data):
    root = out / f"{split_name}_bundle"
    if root.exists():
        shutil.rmtree(root)
    (root / "submissions").mkdir(parents=True)
    chosen = [p for p in projects if split[p["id"]] == split_name]
    for sprint in sorted({p["sprint"] for p in chosen}):
        d = root / "sprints" / sprint
        d.mkdir(parents=True)
        shutil.copy(data / "sprints" / sprint / "sprint.md", d / "sprint.md")
    with open(root / "submissions.jsonl", "w") as idx, open(root / "labels.jsonl", "w") as lab:
        for p in sorted(chosen, key=lambda p: (p["sprint"], p["id"])):
            d = root / "submissions" / p["id"]
            d.mkdir()
            shutil.copy(data / "sprints" / p["sprint"] / "projects" / p["slug"] / "report.md", d / "report.md")
            (d / "meta.md").write_text(f"# {p['title']}\n\n## Summary (by the authors)\n\n{p['summary'].strip()}\n")
            idx.write(json.dumps({"id": p["id"], "sprint": p["sprint"]}) + "\n")
            lab.write(json.dumps({k: p[k] for k in ("id", "sprint", "slug", "title", "winner", "rank", "awards",
                                                     "reason", "team", "authors", "n_reviews", "reviews")}) + "\n")
    return root, chosen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(REPO / ".data/APART_Sprints_Data"))
    ap.add_argument("--out", default=str(REPO / ".build"))
    args = ap.parse_args()
    data, out = Path(args.data) / "data", Path(args.out)
    projects = load(data)

    if SPLIT_FILE.exists():
        split = json.loads(SPLIT_FILE.read_text())["split"]
        missing = [p["id"] for p in projects if p["id"] not in split]
        if missing:
            sys.exit(f"{len(missing)} submissions are not in {SPLIT_FILE}; delete it to re-split on purpose")
    else:
        split = make_split(projects)
        SPLIT_FILE.write_text(json.dumps({"seed": SEED, "split": dict(sorted(split.items()))}, indent=1) + "\n")

    # leak scan of everything a judge can see
    allow = set(json.loads(ALLOW_FILE.read_text())) if ALLOW_FILE.exists() else set()
    unresolved = []
    files = [data / "sprints" / s / "sprint.md" for s in sorted({p["sprint"] for p in projects})]
    files += [data / "sprints" / p["sprint"] / "projects" / p["slug"] / "report.md" for p in projects]
    for f in files:
        rel = str(f.relative_to(data))
        for name, ctx in scan_text(f.read_text()):
            k = hit_key(rel, ctx)
            if k not in allow:
                unresolved.append({"key": k, "file": rel, "kind": name, "context": ctx})
    for p in projects:
        for name, ctx in scan_text(p["summary"]):
            k = hit_key(f"summary:{p['id']}", ctx)
            if k not in allow:
                unresolved.append({"key": k, "file": f"summary:{p['id']}", "kind": name, "context": ctx})
    if unresolved:
        report = out / "leak_hits.json"
        out.mkdir(parents=True, exist_ok=True)
        report.write_text(json.dumps(unresolved, indent=1))
        sys.exit(f"leak scan: {len(unresolved)} unreviewed hits, see {report}. Review each; add the keys of "
                 f"false positives to {ALLOW_FILE} and redact real leaks.")

    for name in ("train", "test"):
        root, chosen = write_bundle(out, name, projects, split, data)
        w = sum(p["winner"] for p in chosen)
        print(f"{name}: {len(chosen)} submissions, {w} winners -> {root}")
    # sanity: no test id in the train bundle and vice versa
    tr = {json.loads(l)["id"] for l in (out / "train_bundle/submissions.jsonl").read_text().splitlines()}
    te = {json.loads(l)["id"] for l in (out / "test_bundle/submissions.jsonl").read_text().splitlines()}
    assert not tr & te, "train and test overlap"
    for sprint in sorted({p["sprint"] for p in projects}):
        ps = [p for p in projects if p["sprint"] == sprint]
        print(f"  {sprint[:40]:40} train {sum(split[p['id']] == 'train' for p in ps):2} "
              f"({sum(split[p['id']] == 'train' and p['winner'] for p in ps)} winners)  "
              f"test {sum(split[p['id']] == 'test' for p in ps):2} "
              f"({sum(split[p['id']] == 'test' and p['winner'] for p in ps)} winners)")


if __name__ == "__main__":
    main()
