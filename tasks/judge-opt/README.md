# Task judge-opt: harness optimization of the judge (proof of concept)

An optimizer task (Claude Code on Sonnet 5.5, in the `optimizer/` sandbox) improves `judge/` using
the training split only. Each checkpoint it records is scored on the held-out test split by a
separate job, outside its sandbox. The agent never sees test data or test scores.

Files:
- `TASK.md`: the agent's brief: rules, budget, checkpoints. `{{DEADLINE}}` and `{{MAX_CHECKPOINTS}}`
  are filled in by `build_seed.py`.
- `prompt.md`: the opening message; it points to TASK.md.
- `build_seed.py`: the starting repo: judge v0 (Sonnet 5.5, low effort, the base-judge configuration,
  test AUC 0.773), the training bundle with labels, an evaluator copy, TASK.md, `eval.sh`.

Launch (from the repo root):
```
PY=optimizer/.venv/bin/python
python3 tasks/judge-opt/build_seed.py --deadline 2026-12-15T13:00Z --max-checkpoints 3
$PY evaluator/modal_run.py eval-image .build/eval-test-full.json          # all 199 test submissions
cd optimizer && ./opt budget --5h 60 --week 40
./opt start judge-opt --prompt-file ../tasks/judge-opt/prompt.md --model claude-sonnet-5-5 \
    --seed ../.build/seed-judge-opt --cpu 2 --memory 4096 --disallow WebSearch WebFetch \
    --block-hosts apartresearch.com www.apartresearch.com github.com api.github.com \
        raw.githubusercontent.com codeload.github.com \
    --max-checkpoints 3 --checkpoint-path judge --eval-image ../.build/eval-test-full.json \
    --deadline 2026-12-15T13:00Z
```

Follow it: `./opt status judge-opt`, `./opt logs judge-opt`, Telegram. Checkpoint scores:
`$PY evaluator/modal_run.py status`, then `fetch judge-opt-ckpt-NNN`. Spend at each checkpoint:
`judge-opt/state/checkpoints.jsonl` on the volume.

Budget (the user's "fixed weekly budget"): optimization ends at the deadline, two weekly windows
at the 40% weekly pause point. At most 3 checkpoints, each costing a full test pass (about 199
judge sessions). Scoring jobs pause at the same points, so the last one may finish after the deadline.

## Status (2026-12-06): stopped, no checkpoints yet

- **First stop:** after one 5-hour window on Dec 5, to free plan usage for the `aar-threat` test.
- **Resumed Dec 5 evening** at a 60% weekly pause point. It ran `agentctl done` after about
  10 minutes, because its first prompt change showed no clear gain on a 60-submission subset. The
  runner now refuses `done` before the deadline.
- **Resumed Dec 6 morning** with that guard. It started a full training-set run of v0, and 89
  submissions (winner AUC 0.87 on 3 sprints) used about 90% of a 5-hour window.
- **Stopped until there is more budget.** The plan's limits had become about 3.5 times tighter per
  judge session than on Dec 4:
  - one Sonnet low-effort judge session (about $0.15) costs about 1% of a 5-hour window and 0.09
    weekly points;
  - a full training pass costs about 27 weekly points;
  - scoring one checkpoint on the test set costs about 18 weekly points.

Before resuming, measure the cost again and tell the agent the real numbers; `TASK.md` doesn't have
them. `./opt resume judge-opt` continues from its repo, where `judge/` now selects variants by
environment (`JUDGE_PROMPT`, `JUDGE_N`). The Dec 15 deadline will probably need moving.
