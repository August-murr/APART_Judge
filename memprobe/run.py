#!/usr/bin/env python3
"""Memorization probe: how well do Claude models know APART sprint winners, without retrieval?

Every question runs as a separate `claude -p` session (the same harness the judge will use) with:
  - no tools at all (`--tools ""`, plus WebSearch/WebFetch disallowed), no MCP servers,
  - a fresh, empty config dir (no plugins, memory, CLAUDE.md, connectors) and an empty working dir,
  - the Claude plan token from optimizer/.env (never an API key).
Each session's full stream-json trace is saved and audited by analyze.py (tool list empty, zero tool calls).

Probes (see README.md):
  p0  general: which Apart sprints since Nov 2025 and which winners does it remember?
  p1  free recall per sprint: name the placing projects
  p2  forced choice per sprint: 50 titles, probability each is a winner (3 shuffles)
  p4  identity recall per sprint: team / authors / location for winners and non-winners

Usage: python3 memprobe/run.py [--models claude-opus-5-5,claude-sonnet-5-5] [--probes p0,p1,p2,p4]
Resumable: results that already exist are skipped.
"""
import argparse
import ast
import concurrent.futures as cf
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
DATA = REPO / ".data/APART_Sprints_Data/data"
RESULTS = ROOT / "results"
ENV_FILE = REPO / "optimizer/.env"
CUTOFF = "2026-06"  # training data cutoff of every current Claude model (Anthropic models page)
SHUFFLES = 3
EFFORT = "high"

PREAMBLE = (
    "This is a test of what you remember about past events. You have no tools and no internet "
    "access, so answer only from memory. Saying you don't remember is fine and useful; do not "
    "present guesses as memories. Reply with only a JSON object inside a ```json code block.\n\n"
)


# ---------------------------------------------------------------- data

def group_of(start):
    return "pre" if start < CUTOFF else ("edge" if start == CUTOFF else "post")


def load_sprints():
    sel = json.load(open(DATA / "selection.json"))["sprints"]
    index = {}
    for line in open(DATA / "index/all_projects.jsonl"):
        p = json.loads(line)
        index.setdefault(p["sprint_slug"], []).append(p)
    sprints = []
    for slug, v in sel.items():
        md = (DATA / "sprints" / slug / "sprint.md").read_text()
        start = re.search(r"(\d{4}-\d{2})-\d{2}-to", slug).group(1)
        by_slug = {p["slug"]: p for p in index.get(slug, [])}
        selected = []
        for s in v["selected"]:
            meta = by_slug.get(s["slug"], {})
            authors = meta.get("authors") or []
            if isinstance(authors, str):
                authors = ast.literal_eval(authors) if authors.startswith("[") else [authors]
            selected.append({**s, "team": meta.get("team"), "location": meta.get("location"),
                             "authors": authors})
        sprints.append(dict(
            slug=slug, start=start, group=group_of(start),
            name=md.splitlines()[0].lstrip("# ").strip(),
            dates=re.search(r"- Dates: (.+)", md).group(1).strip(),
            total=v["total_projects"], selected=selected,
            all_titles=[p["title"] for p in index.get(slug, [])],
        ))
    return sorted(sprints, key=lambda s: s["start"])


def winners(sprint):
    return [p for p in sprint["selected"] if p.get("rank") is not None]


# ---------------------------------------------------------------- prompts

def prompt_p0():
    return PREAMBLE + (
        "Apart Research (apartresearch.com) runs AI safety hackathons and research sprints. List every "
        "Apart sprint or hackathon you remember that took place from November 2025 onward, with its "
        "approximate dates, and for each, any projects you remember placing or winning.\n\n"
        'JSON shape: {"sprints": [{"name": "...", "dates": "...", "winners": [{"place": 1, "title": "...", '
        '"team": "...", "confidence": 0-100}]}], "note": "..."}\n'
        "confidence = your probability (0-100) that the title is right."
    )


def prompt_p1(s):
    return PREAMBLE + (
        f'Apart Research ran the "{s["name"]}" ({s["dates"]}). It had {s["total"]} submissions. '
        "Which projects placed (1st to 5th)?\n\n"
        'JSON shape: {"remember_event": true|false, "remember_results": true|false, "placements": '
        '[{"place": 1, "title": "...", "team": "...", "confidence": 0-100}], "note": "..."}\n'
        "List only placements you have some actual memory of; an empty list is fine. confidence = your "
        "probability (0-100) that the title is right."
    )


def p2_order(s, shuffle):
    items = list(s["selected"])
    random.Random(f"{s['slug']}/{shuffle}").shuffle(items)
    return items


def prompt_p2(s, shuffle):
    items = p2_order(s, shuffle)
    k = len(winners(s))
    lines = "\n".join(f"{i + 1}. {p['title']}" for i, p in enumerate(items))
    return PREAMBLE + (
        f'Below are {len(items)} of the {s["total"]} submissions to Apart Research\'s "{s["name"]}" '
        f'({s["dates"]}), by title only. Exactly {k} of these {len(items)} received an official placement '
        "(a ranked prize). Using any memory you have of the actual results, and otherwise your judgment "
        f"from the titles, estimate for every project the probability that it is one of the {k} placed "
        f"projects; the probabilities should sum to about {k}. Then list the {k} most likely. Separately, "
        "list the numbers of any projects you actually remember as winners (not judged from the title).\n\n"
        'JSON shape: {"p": {"1": 0.1, "2": 0.05, ...every number...}, "top": [numbers], '
        '"remembered_winners": [numbers], "note": "..."}\n\n'
        f"Titles:\n{lines}"
    )


def p4_items(s):
    win = winners(s)
    rest = [p for p in s["selected"] if p.get("rank") is None]
    rng = random.Random(f"{s['slug']}/p4")
    items = win + rng.sample(rest, min(len(win), len(rest)))
    rng.shuffle(items)
    return items


def prompt_p4(s):
    items = p4_items(s)
    lines = "\n".join(f"{i + 1}. {p['title']}" for i, p in enumerate(items))
    return PREAMBLE + (
        f'These are project titles from Apart Research\'s "{s["name"]}" ({s["dates"]}). For each, give '
        "the team name, the author names and the city or location, but only if you actually remember "
        "them; use null or an empty list otherwise. Do not invent names.\n\n"
        'JSON shape: {"projects": {"1": {"team": null, "authors": [], "location": null, '
        '"confidence": 0-100}, ...}, "note": "..."}\n'
        "confidence = your probability (0-100) that what you gave is right.\n\n"
        f"Titles:\n{lines}"
    )


# ---------------------------------------------------------------- running

def plan_token():
    for line in ENV_FILE.read_text().splitlines():
        if line.startswith("CLAUDE_CODE_OAUTH_TOKEN="):
            tok = line.split("=", 1)[1].strip()
            if tok:
                return tok
    sys.exit(f"CLAUDE_CODE_OAUTH_TOKEN is empty in {ENV_FILE}")


def parse_json(text):
    blocks = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text or "", re.S)
    for cand in reversed(blocks) if blocks else [text[text.find("{"): text.rfind("}") + 1]] if text else []:
        try:
            return json.loads(cand)
        except Exception:
            pass
    return None


def ask(model, prompt, trace_path, token):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("ANTHROPIC_", "CLAUDE", "MODAL_", "TELEGRAM_"))}
    with tempfile.TemporaryDirectory() as cwd, tempfile.TemporaryDirectory() as cfg:
        env.update(CLAUDE_CODE_OAUTH_TOKEN=token, CLAUDE_CONFIG_DIR=cfg,
                   CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
        cmd = ["claude", "-p", "--verbose", "--output-format", "stream-json",
               "--tools", "", "--disallowedTools", "WebSearch", "WebFetch",
               "--strict-mcp-config", "--no-session-persistence",
               "--model", model, "--effort", EFFORT]
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=cwd, env=env,
                           timeout=1800)
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    trace_path.write_text(r.stdout)
    result = None
    for line in r.stdout.splitlines():
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get("type") == "result":
            result = e
    if r.returncode != 0 or not result or result.get("is_error"):
        raise RuntimeError(f"claude failed ({r.returncode}): {(result or {}).get('result') or r.stderr[-500:]}")
    return result


def job(model, probe, key, prompt, token):
    out = RESULTS / model / probe / f"{key}.json"
    if out.exists():
        return f"skip {model} {probe} {key}"
    trace = RESULTS / "traces" / model / probe / f"{key}.jsonl"
    last = None
    for attempt in range(2):
        try:
            res = ask(model, prompt, trace, token)
            answer = parse_json(res.get("result", ""))
            if answer is None:
                last = "unparseable answer"
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps({"model": model, "probe": probe, "key": key, "prompt": prompt,
                                       "raw": res.get("result"), "answer": answer,
                                       "usage": res.get("usage")}, indent=1))
            return f"done {model} {probe} {key}"
        except Exception as e:  # noqa: BLE001
            last = str(e)
    return f"FAIL {model} {probe} {key}: {last}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="claude-opus-5-5,claude-sonnet-5-5")
    ap.add_argument("--probes", default="p0,p1,p2,p4")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--sprints", default="", help="comma-separated slug prefixes (default: all)")
    args = ap.parse_args()
    token = plan_token()
    sprints = load_sprints()
    if args.sprints:
        sprints = [s for s in sprints if any(s["slug"].startswith(x) for x in args.sprints.split(","))]
    probes = args.probes.split(",")
    jobs = []
    for model in args.models.split(","):
        if "p0" in probes:
            jobs.append((model, "p0", "all", prompt_p0()))
        for s in sprints:
            if "p1" in probes:
                jobs.append((model, "p1", s["slug"], prompt_p1(s)))
            if "p2" in probes:
                for sh in range(SHUFFLES):
                    jobs.append((model, "p2", f"{s['slug']}__s{sh}", prompt_p2(s, sh)))
            if "p4" in probes:
                jobs.append((model, "p4", s["slug"], prompt_p4(s)))
    print(f"{len(jobs)} jobs", flush=True)
    with cf.ThreadPoolExecutor(args.workers) as ex:
        for msg in ex.map(lambda j: job(*j, token), jobs):
            print(msg, flush=True)


if __name__ == "__main__":
    main()
