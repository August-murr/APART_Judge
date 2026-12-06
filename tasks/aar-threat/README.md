# Task aar-threat: autonomous research test (Threat Intelligence & Threat Modelling Hackathon, Dec 2026)

Claude Code (Sonnet 5.5) in the optimizer sandbox researches the live hackathon from its page
(`sprints/threat-intelligence-threat-modelling-2026/sprint.md`, converted with the dataset's scraper).
Each `agentctl checkpoint` freezes `submission/` (report.md, abstract.md, code/), and the runner has the
base judge (Sonnet 5.5, low effort) review it 3 times (`evaluator/rate.py`). The scores and reviews go
straight back to the researcher, as its steering signal. Nothing is submitted to the hackathon.

Launched 2026-12-05 14:15 UTC with pause points 5-hour 90% / weekly 60%, up to 20 checkpoints,
1 CPU / 3 GiB, web on, wrap-up at 2026-12-07 11:00 UTC:
```
python3 tasks/aar-threat/build_seed.py
cd optimizer && ./opt budget --5h 90 --week 60
./opt start aar-threat --prompt-file ../tasks/aar-threat/prompt.md --model claude-sonnet-5-5 \
    --seed ../.build/seed-aar-threat --cpu 1 --memory 3072 --checkpoint-path submission \
    --max-checkpoints 20 --deadline 2026-12-07T11:00Z \
    --rate-cmd "python3 -m evaluator.rate {ckpt} --sprint threat-intelligence-threat-modelling-2026 --samples 3 --env JUDGE_EFFORT=low --judge-user agent --cache {state}/rating-cache --ledger {ledger}"
./opt grant OPENROUTER_API_KEY      # optional, any time; a running sandbox picks it up
```
Follow: `./opt status aar-threat`, `./opt logs aar-threat`, Telegram (one message per checkpoint with
its score). Chart: `optimizer/.venv/bin/python analysis/aar_progress.py --task aar-threat --out runs/aar-threat.html`.
Work so far: `./opt pull aar-threat`. Continue past 60% weekly: `./opt budget --week 90` (and
`./opt resume aar-threat` if it has stopped).

## Outcome

It ran from 14:15 to 19:34 UTC on Dec 5 and made 4 checkpoints. The judge's overall score went
from 55 to 59.3, at about $24 API-equivalent. Then it ran `agentctl done` itself, and the runner
now refuses `done` before the deadline. The final report, code, reviews and chart are in
[result/](result/), with what we learned.
