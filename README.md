# APART_Judge

A judge that rates APART research-sprint submissions, each on its own merits, built on Claude Code.
Its accuracy is checked afterwards: within each sprint, where do the real winners land when
submissions are sorted by the judge's score?

| Folder | What |
|---|---|
| [`env/`](env/) | `prepare.py` builds the judge environment from the [APART dataset](https://github.com/August-murr/APART_Sprints_Data): a fixed 60/40 train/test split per sprint (`split.json`), judge-visible bundles with labels kept apart, and a leak scan (`leak_allow.json` lists reviewed false positives). Output goes to `.build/` (git-ignored). |
| [`judge/`](judge/) | The base judge (v0): one Claude Code session, no tools, APART's rubric, an overall score from 0 to 100, and a written review. |
| [`evaluator/`](evaluator/) | Runs a judge on a bundle, one submission at a time; scores it (winner AUC), prices it (API-equivalent dollars, plan usage, time) and audits every session for leaks. See [evaluator/README.md](evaluator/README.md). |
| [`analysis/`](analysis/) | `base_judge.py` draws the base judge's accuracy against its cost per submission (one point per model) as a self-contained HTML page. |
| [`memprobe/`](memprobe/) | Checks whether Claude models remember the winners without retrieval. They don't: pre- and post-cutoff sprints score the same. |
| [`optimizer/`](optimizer/) | Runs long Claude Code tasks unattended on Modal: persistence across sandbox restarts, scheduling around the Claude plan's usage windows, and chat with the user over Telegram. See [optimizer/README.md](optimizer/README.md). |

Setup in a fresh Codespace: clone the dataset to `.data/APART_Sprints_Data`, fill in
`optimizer/.env`, install the `claude` CLI (`npm i -g @anthropic-ai/claude-code@2.1.332`), then run
`python3 env/prepare.py`.
