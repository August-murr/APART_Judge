# Evaluation: judge 5e8aa1f3f317b53b {"JUDGE_MODEL": "claude-sonnet-5-5", "JUDGE_EFFORT": "low"}

- Submissions judged: 199 of 199; failed: 0
- Leak audit (deterministic): clean, 0 warnings
- **Winner AUC: 0.773** (95% CI 0.699–0.845; 0.5 = chance) over 10 sprints
- Winners' mean percentile: 0.243 (0 = top, 0.5 = chance); winners in each sprint's top-k: 6 (chance 2.61)
- Cost: $23.05 total, $0.1158 per submission (Claude, API-equivalent $23.00; Claude Code reports $23.00; compute $0.05)
- Time: 12.3s per submission, run 431.5s
- Plan usage during the run: five_hour 0% → 50%, seven_day 22% → 26%

| sprint | n | winners | AUC | winner ranks |
|---|---|---|---|---|
| ai-collusion-research-sprint-2026-10-23-to-20 | 20 | 2 | 0.92 | [2.0, 4.0] |
| ai-control-hackathon-2026-03-20-to-2026-03-22 | 20 | 2 | 0.69 | [4.5, 9.5] |
| ai-incident-response-sprint-2026-09-11-to-202 | 20 | 2 | 0.76 | [4.0, 7.5] |
| ai-manipulation-hackathon-2026-01-09-to-2026- | 20 | 2 | 0.96 | [1.0, 3.5] |
| def-acc-hackathon-2025-11-21-to-2025-11-23 | 20 | 4 | 0.59 | [5.0, 8.0, 10.5, 12.5] |
| digital-minds-research-sprint-2026-08-14-to-2 | 20 | 2 | 0.82 | [2.0, 7.5] |
| global-south-ais-hackathon-2026-06-19-to-2026 | 20 | 2 | 0.75 | [1.0, 11.0] |
| secret-loyalties-hackathon-2026-07-24-to-2026 | 20 | 2 | 0.83 | [4.0, 5.0] |
| secure-program-synthesis-hackathon-2026-05-22 | 20 | 2 | 0.53 | [7.5, 12.5] |
| the-technical-ai-governance-challenge-2026-01 | 19 | 2 | 0.87 | [1.5, 6.0] |
- Leak audit (Haiku, 198 sessions read): clean, 1 not checked; audit cost $0.064
