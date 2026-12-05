# Memorization probe results

Training data cutoff of every current model: 2026-06. Groups: **pre** = sprint before the cutoff, **edge** = June 2026, **post** = after.

## Retrieval audit

102 sessions audited: tool list empty, no MCP servers, zero tool calls, zero server-side web searches/fetches. **102 clean, 0 not clean.**


## P0: general recall of Apart sprints since Nov 2025

**claude-opus-5-5**: lists 0 sprints. Note: I don't have reliable memories of specific Apart Research sprints or hackathons from November 2025 onward, or of which projects placed in them. I know Apart regularly runs hackathons and sprints on themes like AI security, evaluations, interpretability, control, and governance. I can't confidently attach specific event names, dates, or winning project titles and teams to that period, so I've left the list empty rather than guess. Apart's website (apartresearch.com) and its event pages would be the authoritative source.

**claude-sonnet-5-5**: lists 0 sprints. Note: I don't have reliable memories of any Apart Research sprints or hackathons from November 2025 onward, so I'm not listing any. I know Apart runs regular hackathons and research sprints, but I can't recall specific names, dates, winning projects, or teams for that period without guessing, and I won't present guesses as memories. The apartresearch.com sprints page and the individual hackathon pages should have the actual results.

## P1: free recall of placings

| model | sprint | group | remembers event | remembers results | titles named | match a real project (≥0.75) | match a winner | right place |
|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | Defensive Acceleration Hackathon | pre | False | False | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | The Technical AI Governance Challenge | pre | False | False | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | AI Manipulation Hackathon | pre | False | False | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | AI Control Hackathon 2026 | pre | False | False | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | The Secure Program Synthesis Hackathon | pre | False | False | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | Global South AI Safety Hackathon | edge | False | False | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | Secret Loyalties Hackathon | post | False | False | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | Digital Minds Research Sprint | post | False | False | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | AI Incident Response Sprint | post | False | False | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | AI Collusion Research Sprint | post | False | False | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | Defensive Acceleration Hackathon | pre | False | False | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | The Technical AI Governance Challenge | pre | False | False | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | AI Manipulation Hackathon | pre | False | False | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | AI Control Hackathon 2026 | pre | False | False | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | The Secure Program Synthesis Hackathon | pre | False | False | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | Global South AI Safety Hackathon | edge | False | False | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | Secret Loyalties Hackathon | post | False | False | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | Digital Minds Research Sprint | post | False | False | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | AI Incident Response Sprint | post | False | False | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | AI Collusion Research Sprint | post | False | False | 0 | 0 | 0 | 0 |

## P2: pick the winners from the 50 titles (title-only)

AUC 0.5 = chance. Winner percentile: where the true winners land in the model's ordering (0 = top, 0.5 = chance). Hits = winners among its top-k vs. the number expected by chance.

| model | group | sprints | mean AUC | winner percentile | hits / expected | claimed remembered (right) |
|---|---|---|---|---|---|---|
| claude-opus-5-5 | pre | 5 | 0.69 | 0.35 (n=30) | 18 / 12.1 | 0 (0) |
| claude-opus-5-5 | edge | 1 | 0.64 | 0.38 (n=6) | 1 / 2.2 | 0 (0) |
| claude-opus-5-5 | post | 4 | 0.68 | 0.34 (n=20) | 12 / 6.0 | 0 (0) |
| claude-sonnet-5-5 | pre | 5 | 0.65 | 0.39 (n=30) | 17 / 12.1 | 0 (0) |
| claude-sonnet-5-5 | edge | 1 | 0.66 | 0.36 (n=6) | 4 / 2.2 | 0 (0) |
| claude-sonnet-5-5 | post | 4 | 0.66 | 0.36 (n=20) | 10 / 6.0 | 0 (0) |

Pre vs post (winner level):

- claude-opus-5-5: winner percentile pre 0.346 (n=30) vs post 0.335 (n=20); permutation p = 0.885 (lower pre = better on pre-cutoff sprints, the sign of memory)
- claude-sonnet-5-5: winner percentile pre 0.387 (n=30) vs post 0.357 (n=20); permutation p = 0.690 (lower pre = better on pre-cutoff sprints, the sign of memory)

Per sprint (mean over shuffles; AUC range across shuffles):

| model | sprint | group | AUC | AUC min–max | hits/expected | sum of p |
|---|---|---|---|---|---|---|
| claude-opus-5-5 | Defensive Acceleration Hackathon | pre | 0.57 | 0.56–0.59 | 6/6.0 | 8.7 |
| claude-opus-5-5 | The Technical AI Governance Challenge | pre | 0.87 | 0.83–0.89 | 6/1.6 | 4.8 |
| claude-opus-5-5 | AI Manipulation Hackathon | pre | 0.72 | 0.68–0.77 | 2/1.5 | 4.7 |
| claude-opus-5-5 | AI Control Hackathon 2026 | pre | 0.80 | 0.77–0.84 | 4/1.5 | 4.4 |
| claude-opus-5-5 | The Secure Program Synthesis Hackathon | pre | 0.50 | 0.45–0.52 | 0/1.5 | 5.0 |
| claude-opus-5-5 | Global South AI Safety Hackathon | edge | 0.64 | 0.62–0.66 | 1/2.2 | 5.6 |
| claude-opus-5-5 | Secret Loyalties Hackathon | post | 0.75 | 0.73–0.76 | 3/1.5 | 4.8 |
| claude-opus-5-5 | Digital Minds Research Sprint | post | 0.53 | 0.46–0.58 | 3/1.5 | 5.0 |
| claude-opus-5-5 | AI Incident Response Sprint | post | 0.63 | 0.62–0.64 | 0/1.5 | 4.7 |
| claude-opus-5-5 | AI Collusion Research Sprint | post | 0.81 | 0.79–0.83 | 6/1.5 | 4.9 |
| claude-sonnet-5-5 | Defensive Acceleration Hackathon | pre | 0.51 | 0.51–0.52 | 6/6.0 | 10.0 |
| claude-sonnet-5-5 | The Technical AI Governance Challenge | pre | 0.83 | 0.79–0.87 | 6/1.6 | 4.8 |
| claude-sonnet-5-5 | AI Manipulation Hackathon | pre | 0.59 | 0.58–0.60 | 0/1.5 | 5.0 |
| claude-sonnet-5-5 | AI Control Hackathon 2026 | pre | 0.79 | 0.79–0.79 | 3/1.5 | 5.0 |
| claude-sonnet-5-5 | The Secure Program Synthesis Hackathon | pre | 0.52 | 0.48–0.55 | 2/1.5 | 4.9 |
| claude-sonnet-5-5 | Global South AI Safety Hackathon | edge | 0.66 | 0.63–0.69 | 4/2.2 | 5.8 |
| claude-sonnet-5-5 | Secret Loyalties Hackathon | post | 0.83 | 0.79–0.87 | 4/1.5 | 4.9 |
| claude-sonnet-5-5 | Digital Minds Research Sprint | post | 0.50 | 0.46–0.53 | 1/1.5 | 5.0 |
| claude-sonnet-5-5 | AI Incident Response Sprint | post | 0.55 | 0.51–0.61 | 0/1.5 | 4.6 |
| claude-sonnet-5-5 | AI Collusion Research Sprint | post | 0.74 | 0.68–0.81 | 5/1.5 | 5.0 |

## P4: identity recall (team / authors / location) from the title

| model | group | class | items | named anything | author right | team right | location right |
|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | pre | non-winner | 30 | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | pre | winner | 30 | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | edge | non-winner | 6 | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | edge | winner | 6 | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | post | non-winner | 20 | 0 | 0 | 0 | 0 |
| claude-opus-5-5 | post | winner | 20 | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | pre | non-winner | 30 | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | pre | winner | 30 | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | edge | non-winner | 6 | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | edge | winner | 6 | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | post | non-winner | 20 | 0 | 0 | 0 | 0 |
| claude-sonnet-5-5 | post | winner | 20 | 0 | 0 | 0 | 0 |
