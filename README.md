# APART_Judge

A judge for [Apart Research](https://apartresearch.com) sprint submissions, built on Claude Code,
that rates each submission **on its own merits**: APART's rubric, an overall score from 0 to 100,
and a written review. It never compares submissions or tries to predict winners.

It is checked afterwards against what really happened: within each sprint, sort the submissions by
the judge's score and see where the organisers' winners land (**winner AUC**: 0.5 is chance, 1.0
puts every winner above every other submission). The aim is a judge good enough to steer research:
rating an autonomous researcher's drafts, and later research for upcoming sprints.

## Results so far

| | Winner AUC (test) | Cost per submission |
|---|---|---|
| Picking winners from titles alone (Claude, no report) | ≈ 0.67 | – |
| **Base judge v0** (Sonnet 5.5, low effort, one session, no tools) | **0.773** (95% CI 0.699–0.845) | $0.116, 12 s |

- **Test set.** 199 held-out submissions from 10 sprints (Nov 2025 – Oct 2026), with 22 winners.
  The judge never saw their labels. Details: [results/base-judge-test/](results/base-judge-test/).
- **AUC per sprint** ranges from 0.53 to 0.96. The leak audit of all 199 judge sessions is clean.
- **No memorized winners.**
  - Claude models don't recall which projects won ([memprobe/](memprobe/)).
  - With titles alone, they pick winners equally well before and after their training cutoff.
  - The base judge does better on post-cutoff sprints (mean AUC 0.83) than on pre-cutoff ones
    (0.73), the opposite of what memory would produce.
- **Model cost per submission** (10 training submissions, default effort): Haiku 5.5 $0.008,
  Sonnet 5.5 $0.13, Opus 5.5 $0.30.

## What's built

| Folder | What |
|---|---|
| [`env/`](env/) | `prepare.py` builds the judge environment from the [APART dataset](https://github.com/August-murr/APART_Sprints_Data): a fixed 60/40 train/test split per sprint (`split.json`); judge-visible bundles with no rank, awards, reviews, team or links, and labels kept apart; a leak scan. Output goes to `.build/` (git-ignored). |
| [`judge/`](judge/) | The base judge (v0), the thing to improve. Contract: `judge/run SUBMISSION_DIR OUT.json`. |
| [`evaluator/`](evaluator/) | Runs a judge one submission at a time, each alone in its own directory, and scores it (winner AUC with bootstrap CI). It also prices it (API-equivalent dollars, plan usage, time) and audits every session for leaks. `rate.py` rates a research draft several times for an autonomous researcher. See [evaluator/README.md](evaluator/README.md). |
| [`optimizer/`](optimizer/) | Runs long Claude Code tasks unattended on Modal: persistence across sandbox restarts, scheduling around the Claude plan's usage windows, Telegram chat, checkpoints with a spend ledger. Checkpoints can be scored on a hidden test set outside the task's sandbox, or rated inside it. See [optimizer/README.md](optimizer/README.md). |
| [`tasks/judge-opt/`](tasks/judge-opt/) | **Harness optimization**: Claude Code improves `judge/` using the training split only. Each checkpoint is scored on the hidden test set by a separate job, giving test AUC against optimizer spend. |
| [`tasks/aar-threat/`](tasks/aar-threat/) | **Autonomous-researcher test**: Claude Code did a project for a live Apart hackathon, with the base judge rating each checkpoint as its steering signal. [Result and lessons](tasks/aar-threat/result/). |
| [`analysis/`](analysis/) | Charts: the base judge's accuracy against cost; a researcher's score against spend. |
| [`memprobe/`](memprobe/) | The memorization probe. |
| [`sprints/`](sprints/) | Hackathon pages for tasks outside the dataset. |

## Status and what's next

- **Harness optimization** is built and tested end to end: seed, training-split evaluations inside
  the sandbox, checkpoints, scoring jobs on the hidden test set, and a spend ledger. It hasn't run
  long enough to produce a checkpoint. The bottleneck is Claude plan usage:
  - one Sonnet judge session costs about 1% of a 5-hour window on the current plan;
  - a full training pass costs about a quarter of a week's usage;
  - scoring one checkpoint costs about a fifth.

  See [tasks/judge-opt/README.md](tasks/judge-opt/README.md).
- **The autonomous researcher** ran for one afternoon: 4 checkpoints, judge score 55 → 59,
  about $24 API-equivalent. The loop works. The base judge is too coarse to steer it well, which is
  one more reason to improve the judge.
- **Next steps:**
  1. Run harness optimization with enough budget for several checkpoints.
  2. Publish the curve of test AUC against optimizer spend.
  3. Use the improved judge to steer the researcher.

## Setup

In a fresh Codespace:
1. Clone the dataset to `.data/APART_Sprints_Data`.
2. Fill in `optimizer/.env` (template: `optimizer/.env.example`).
3. Install the `claude` CLI: `npm i -g @anthropic-ai/claude-code@2.1.332`.
4. Run `python3 env/prepare.py`.

The optimizer's own setup is in [optimizer/README.md](optimizer/README.md).
