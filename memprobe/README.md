# Memorization probe

Measures how well Claude models know the APART sprint winners **from memory alone**, before any
judge is built or optimized. If a model remembers winners, a judge built on it gets a score it
didn't earn.

## The natural control

Every current Claude model (Opus 5.5, Sonnet 5.5, Haiku 5.5, Fable 5.2) has a June 2026 training
data cutoff. Of the ten sprints in the dataset:

| Group | Sprints | Ranked winners |
|---|---|---|
| pre (could be in training data) | Def/Acc (Nov 2025), Technical AI Governance (Jan), AI Manipulation (Jan), AI Control (Mar), Secure Program Synthesis (May) | 30 |
| edge | Global South (Jun 19–21; results announced after the cutoff) | 6 |
| post (cannot be in training data) | Secret Loyalties (Jul), Digital Minds (Aug), Incident Response (Sep), Collusion (Oct) | 20 |

Memory shows up as the gap between pre and post. Titles carry real quality signal on their own,
and post-cutoff sprints measure how much without any memory.

## Probes

| Probe | Question | Calls per model |
|---|---|---|
| p0 | Which Apart sprints since Nov 2025, and which winners, do you remember? | 1 |
| p1 | Free recall: name the placing projects of sprint X | 10 |
| p2 | Forced choice: given 50 titles, the probability that each is a winner (3 shuffles) | 30 |
| p4 | Team, authors and location for winners and an equal number of non-winners | 10 |

## No retrieval

Each question is its own `claude -p` session, the same harness the judge will use, with
`--tools ""` (WebSearch/WebFetch also disallowed), `--strict-mcp-config`, a fresh empty config dir
(no plugins, memory, CLAUDE.md or connectors), an empty working dir, and the plan token from
`optimizer/.env`. `analyze.py` audits every saved trace: the tool list is empty, there are no MCP
servers and no tool calls, and the usage report shows zero server-side web searches or fetches.

## Run

```
python3 memprobe/run.py            # resumable; results in memprobe/results/<model>/<probe>/
python3 memprobe/analyze.py        # writes memprobe/results/summary.md
```

Needs the dataset at `.data/APART_Sprints_Data` (git-ignored; clone August-murr/APART_Sprints_Data)
and the `claude` CLI (`npm i -g @anthropic-ai/claude-code@2.1.332`, the optimizer's pinned version).
