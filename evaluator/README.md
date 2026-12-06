# Evaluator

Runs a judge on a bundle of submissions, **one submission per run, each judged on its own**, then
scores the judge, prices what it cost, and audits every Claude session for leaks.

```
python3 env/prepare.py                                   # once: split + bundles in .build/
python3 -m evaluator.evaluate --bundle .build/test_bundle --judge judge --out runs/base-sonnet \
    --env JUDGE_MODEL=claude-sonnet-5-5 --workers 5
python3 -m pytest -q evaluator/tests                     # unit tests, free
```

On Modal, as a job that shuts down at the pause point and is restarted by the optimizer's scheduler
after each usage reset (nothing runs, and nothing is billed, while it waits):
```
PY=optimizer/.venv/bin/python
$PY evaluator/modal_run.py start NAME --bundle .build/test_bundle --sample 0 \
    --env JUDGE_MODEL=claude-sonnet-5-5 --env JUDGE_EFFORT=low     # --sample N: N random submissions
$PY evaluator/modal_run.py status NAME        # progress, pause, next restart
$PY evaluator/modal_run.py fetch NAME         # copy results to runs/modal/NAME/
$PY evaluator/modal_run.py stop NAME
$PY evaluator/modal_run.py eval-image OUT.json [--sample N]   # scorer for an optimizer task's checkpoints
```
Results live on volume `apart-optimizer-data` under `/_judge-tests/NAME/`: `ranked.md`, `judgements/`,
`metrics.json`, `cost.json`, `audit.json`, `audit_llm.json` (at the end), `report.md`, `judge/` (the
code used), and per submission under `cache/<hash>/sessions/<id>/` the prompt, the stream-json trace
and Claude Code's own session file. Judges run as the unprivileged user `agent`; labels are root-only.

Options: `--per-sprint N` (stratified subset), `--ids FILE`, `--reserve-5h 0.60 --reserve-week 0.20`
(stop at these shares of the plan's usage windows), `--no-llm-audit`, `--compute-usd-per-hour X`
(price of the machine running the judges; 0 in the Codespace), `--state-file F` (running / paused +
resume_at / done, for a scheduler that restarts the run; compute time adds up across restarts),
`--judge-user U` (run judges as an unprivileged user), `--ledger F` (append each judged submission's
token use; default `$APART_LEDGER`).

Inside an optimizer task the pause points default to the runner's (`$OPT_RESERVE`), and the plan
token comes from `$APART_CLAUDE_TOKEN_FILE` (Claude Code strips it from its Bash tool). The shim is
copied to local disk and made executable on every run, and `judge/run` is made executable in each
judge's directory, because the task's volume drops executable bits. `eval-image` builds an image
with the evaluator and the test bundle but no judge, and writes its id and command to OUT.json for
`./opt start --eval-image` (see optimizer/README.md, "Checkpoints").

## The judge contract

`judge/run SUBMISSION_DIR OUT.json`, run in a fresh temporary directory:
- `SUBMISSION_DIR` has `report.md`, `meta.md` (title and the authors' summary) and `sprint.md`.
- `OUT.json` must have `impact`, `execution`, `presentation` (1–5, APART's rubric), `overall`
  (0–100), `strengths`, `weaknesses`, `suggestions`, `rationale`.
- The judge calls Claude only as `claude -p ...`. That resolves to the evaluator's shim.

The judge never sees labels, other submissions, or what the others scored. Ranking happens only in
the evaluator, after every submission has its score.

## Accuracy

Per sprint, submissions are ranked by `overall`. **Winner AUC** is the chance that a winner
outscores a non-winner, with ties counting half. It is averaged over sprints (0.5 = chance) and
equals 1 minus the winners' mean percentile. Also reported: a bootstrap 95% CI, the winners'
ranks per sprint, and how many winners land in each sprint's top k. A failed judgement ranks last.
Reference floor: picking from **titles alone** gives AUC ≈ 0.67 (`memprobe/`).

## Cost

Every Claude session goes through `shim/claude`, which saves its full stream-json trace.
- **Claude, API-equivalent dollars**: per model, tokens × list price (`prices.py`), counting input,
  cache writes (1-hour: 2× input), cache reads and output, thinking included. Claude Code's own
  `costUSD` figure is reported next to it. They agree to the cent, except when Opus 5.5 declines and
  Claude Code retries on Opus 4.8: Claude Code then prices the 4.8 cache writes at the 5-minute
  rate, and we use the published 1-hour rate.
- **Plan usage**: the 5-hour and weekly utilization from the first to the last session. It is
  account-wide, so other use in the same window counts too.
- **Compute**: wall time × `--compute-usd-per-hour`.
- **Time**: per submission and for the whole run.

Results go to `cost.json` (totals, per submission, per model). Each per-submission record keeps
its own sessions, so cost can be broken down any way later. New kinds of spend (other APIs) get a
field in the per-submission record and a line in `cost.json`.

## Leak checks

Prevention:
- The judge gets only its own submission's files.
- The shim always denies WebSearch and WebFetch (flag plus settings).
- The shim uses a fresh config dir: no plugins, memory or connectors.
- The shim never passes an API key.

Detection, two layers, both recorded in the run folder:
1. **`audit.py` (deterministic, every session).** Invalid if any of these appear:
   - a web search or fetch, by tool call or in the server-side usage report;
   - a network command (curl, wget, requests, urllib, gh, git clone, …);
   - a blocked domain (Apart, Discord, LinkedIn, X, GitHub, LessWrong, search engines);
   - a file tool reading outside the judge's own directory.

   Warnings: other URLs, web tools merely being available, text claiming to remember an outcome,
   and a review written with no logged Claude session. The judge's code is also scanned for calls
   that bypass the shim.
2. **`audit_llm.py` (Claude Haiku 5.5, no tools).** Reads condensed traces in batches and flags
   retrieval attempts or recalled outcomes that rules miss. It runs through the shim, so it is
   logged and priced too.

**Known gap:** in the Codespace the judge runs as your user with network access, so the checks
above are what keep it honest. File and network isolation that a judge cannot get around (an
unprivileged user and an Anthropic-only network allowlist in a Modal sandbox) is planned for the
optimization phase.
