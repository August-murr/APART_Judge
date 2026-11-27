# Notes for Claude Code sessions

- `optimizer/` is a finished, tested building block: long-running Claude Code tasks on Modal. Read
  `optimizer/README.md` before changing it. It covers the design, Modal object names, what a clone
  must provide, tests, and pitfalls.
- Secrets live in `optimizer/.env` (git-ignored; template in `optimizer/.env.example`). Never print
  them, pass them on a command line, or commit them.
- The Modal workspace also holds unrelated apps (for example `aar`). Only touch objects whose names
  start with `apart-optimizer`.
- Commit identity: this repo's local git config sets the author. Don't override it with the
  Codespace's global identity.
