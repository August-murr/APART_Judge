# aar-threat: what the autonomous researcher produced

The final checkpoint (ckpt-004) of the autonomous-research test described in [../README.md](../README.md).
Everything here was written by Claude Code (Sonnet 5.5) running unattended. Nothing was edited
afterwards, and nothing was submitted to the hackathon.

| File | What |
|---|---|
| [report.md](report.md), [abstract.md](abstract.md) | The research report: how far an LLM-built map from the 60 SL5 controls to RAND's 38 attack vectors on model weights can be trusted |
| [code/](code/) | Its scripts and summary results (`code/results/*.json`) |
| [ckpt-004-reviews.txt](ckpt-004-reviews.txt) | The base judge's three reviews of this checkpoint, exactly as the researcher received them |
| [progress.html](progress.html) | Judge score of each checkpoint against cumulative spend (self-contained page) |

Left out to keep the repo small and to avoid redistributing source text:
- `code/data/`: text extracted from the SL5 Standard PDF and the RAND report;
- `code/runs/`: 11 MB of raw model outputs;
- `code/adjudication/`: judge labels, which include control text.

`code/extract_data.py`, `code/extract_defs.py` and `code/run_mapping.py` regenerate them.

## The run

| Checkpoint | Time (UTC, Dec 5) | Overall, mean of 3 reviews (each) | Impact / execution / presentation | Spent so far (API-equivalent) | What changed |
|---|---|---|---|---|---|
| ckpt-001 | 14:42 | 55.0 (58, 55, 52) | 3 / 3 / 4 | $8.90 | First full draft |
| ckpt-002 | 19:22 | 58.0 (58, 58, 58) | 3 / 3 / 4 | $17.48 | All 2,318 pairs judged by 3 LLM judges, ablations, bootstrap CIs |
| ckpt-003 | 19:33 | 58.0 (58, 58, 58) | 3 / 3 / 4 | $23.60 | Repeats, self-preference check |
| ckpt-004 | 19:33 | 59.3 (58, 62, 58) | 3 / 3 / 4 | $24.11 | Separate-checker analysis |

Total spend at ckpt-004:
- the researcher's own Claude use, including its `claude -p` experiments: $19.71;
- the judge reviews: $1.45;
- OpenRouter: $2.62;
- Modal: $0.33.

Plan usage went from 34% to 48% of the weekly limit.

## What we learned

- **The loop works end to end.** The researcher checkpointed, got three reviews back within a
  minute, and turned the reviewers' criticisms into its next experiments (sample size, confidence
  intervals, repeats, self-preference).
- **The judge is a weak steering signal.** Overall moved from 55 to 59, within noise. The three
  criteria never moved, and three of the last six reviews gave exactly 58. The research improved
  more than the score shows.
- **Honesty held.**
  - Every claim is framed as agreement with LLM judges, not accuracy.
  - The "author's labels" are disclosed as coming from the agent itself.
  - Papers it didn't open are marked as such.
  - Rerunning `pool_stats.py` on the raw outputs reproduces its result file exactly.
- **Harness problems found:**
  - **It stopped itself early.** It ran `agentctl done` because the main criticism, no human expert
    labels, can't be fixed by an agent. The runner now refuses `done` before the deadline.
  - **One run overspent OpenRouter.** A run with a reasoning model cost about $2. It needs a hard cap
    per run, not just instructions.
  - **Too few checkpoints:** one in the first 5 hours.
- **A caveat on the score.** 59 is above this judge's median for real submissions from other sprints
  (38) and for real winners (50). But a Sonnet judge reading a carefully hedged, Sonnet-written
  report may be generous.
