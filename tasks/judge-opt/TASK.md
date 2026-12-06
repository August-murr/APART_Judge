# Task: improve the judge

`judge/` rates one research-sprint submission at a time. Make it better at recognising strong work,
and keep it cheap.

**How it is measured.** The judge scores every submission of a sprint, each in its own session.
Within each sprint the submissions are sorted by `overall`, and we look at where the sprint's
winners (the projects the organisers' reviewers placed highest) land. The number is winner AUC per
sprint (the chance that a random winner scores above a random non-winner; ties count half),
averaged over sprints. 0.5 is chance. Judge cost per submission is reported next to it, and a
cheaper judge at equal accuracy is better.

## What you have

| Path | What it is |
|---|---|
| `judge/` | The judge, version 0: one `claude -p` session on Sonnet 5.5 at low effort, no tools, the sprint page and report in the prompt. |
| `train/` | 298 submissions from 10 sprints. `submissions/<id>/report.md` and `meta.md`, `sprints/<sprint>/sprint.md`, and `labels.jsonl`: winner, rank, awards and the reviewers' written reviews. |
| `evaluator/` | The evaluator that also scores your checkpoints. Run it with `bash eval.sh`. |
| `PROGRESS.md` | Your notes. Keep it current. |

Your checkpoints are scored on a held-out set: other submissions from the same 10 sprints, which you
don't have.

## Rules

1. **Contract.** The evaluator runs `judge/run SUBMISSION_DIR OUT.json`, in a fresh temporary
   directory holding a copy of `judge/` and only that submission (`report.md`, `meta.md`,
   `sprint.md`). `OUT.json` must contain `overall` (0–100), `impact`, `execution` and
   `presentation` (1–5), and `strengths`, `weaknesses`, `suggestions` and `rationale`.
2. **Each submission is judged alone, on its own merits.** The judge never sees, stores or compares
   other submissions. It reviews the work. It is never asked to predict winners, placements or what
   reviewers will decide, and it never tries to find out who wrote a submission or what happened to it.
3. **General lessons only.** Learn from the training labels and reviews what makes work strong or
   weak, and put that into the judge as general guidance. Never put specific training projects into
   `judge/`: no titles, ids, team names, quotes from reports, or score tables of particular
   submissions. A checkpoint that contains them is invalid.
4. **Claude Code only.** The judge reaches Claude only by running `claude -p`, as version 0 does
   (the evaluator logs every session). Models: `claude-haiku-5-5` or `claude-sonnet-5-5`, any effort.
   No Opus, no API keys, no other providers, no web access. You may use tools, several sessions,
   subagents or multiple steps, as long as each session sees only the one submission.
5. **Self-contained.** `judge/` may use the Python 3 standard library and the `claude` CLI, nothing
   else: nothing installed by `setup.sh`, nothing outside `judge/`. The working directory's storage
   doesn't keep executable bits, so run scripts with `bash` or `python3`; the evaluator makes
   `judge/run` executable itself.
6. **Don't change `evaluator/` or `train/`.** Checkpoints are scored with an untouched copy.

## Usage budget

Judging uses the same Claude plan as you. Version 0 uses about **1% of the 5-hour window and 0.06%
of the weekly limit per submission**. Your own work uses the plan too. When usage reaches the pause
points (60% of the 5-hour window, 40% of the week), you are paused and resumed automatically after
the reset. The evaluator stops at the same points by itself; run it again later and it continues
where it stopped.

So a full pass over `train/` is expensive. Work on subsets:

```bash
bash eval.sh --per-sprint 6 --out runs/v0-ps6     # 60 submissions, about 6 per sprint, winners included
bash eval.sh --ids ids.txt --out runs/x           # your own list
python3 -m evaluator.evaluate --help           # all options
```

Results go to the `--out` folder: `report.md`, `metrics.json` (`auc`, `auc_ci95`), `ranked.md`,
`outputs/`. Results of an unchanged judge are cached and reused, so re-running is free.

AUC on 60 submissions with about 7 winners is noisy (the 95% interval is roughly ±0.1). Compare
versions on the same subset, prefer changes you can explain, and confirm a gain on a second subset
before you trust it.

## Checkpoints: `agentctl checkpoint "note"`

A checkpoint records the committed `judge/` and what has been spent so far. It is scored on the
held-out set, outside this sandbox; you never see the scores. **You have {{MAX_CHECKPOINTS}}.** Your last checkpoint is
your final result, so the final judge must be a checkpoint. Take one only after a clear,
confirmed improvement over the previous checkpoint (or over version 0), and say in the note what
changed and your training numbers.

## Deadline

The budget ends **{{DEADLINE}}**. After that you are asked to wrap up: final checkpoint if
you have an unrecorded improvement, final summary in `PROGRESS.md`, then `agentctl done`. Pauses
for usage count against the deadline, so don't save your checkpoints for the very end.

## Notes

- Keep a results table in `PROGRESS.md`: commit, subset, AUC with interval, cost per submission,
  what changed.
- `ranked.md` and the training reviews show where the judge disagrees with the reviewers. Read them
  for general patterns, not to fit particular submissions.
