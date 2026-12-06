"""Names and the sandbox image. Everything in Modal is prefixed so it can't
collide with other projects in the same workspace."""
from pathlib import Path

import modal

APP = "apart-optimizer"
VOLUME = "apart-optimizer-data"
DICT = "apart-optimizer-state"
CLAUDE_SECRET = "apart-optimizer-claude"
TELEGRAM_SECRET = "apart-optimizer-telegram"  # bot token, your chat ID, webhook secret, relay token
RELAY_SECRET = "apart-optimizer-relay"        # for the sandbox: relay URL and token only


def grant_secret(var: str) -> str:
    """One Modal Secret per key granted with ./opt grant."""
    return "apart-optimizer-grant-" + var.lower().replace("_", "-")
SANDBOX_NAME = "active"  # one fixed name: Modal refuses a second running one

# Pinned: the rate_limit_event fields we rely on were checked on this version.
CLAUDE_VERSION = "2.1.332"
AGENT_UID = 1000

RUNTIME = Path(__file__).resolve().parent.parent / "runtime"
# APART files baked into the task image at /opt/apart (root-owned, read-only for the agent): the
# evaluator, the base judge and live sprint pages, used to rate research checkpoints (evaluator/rate.py).
APART = Path(__file__).resolve().parent.parent.parent


def volume() -> modal.Volume:
    return modal.Volume.from_name(VOLUME, create_if_missing=True, version=2)


def base_image() -> modal.Image:
    return (
        modal.Image.debian_slim(python_version="3.12")
        .apt_install("curl", "git", "ca-certificates", "procps", "build-essential", "jq")
        .run_commands(
            f"curl -fsSL https://claude.ai/install.sh | bash -s {CLAUDE_VERSION}",
            "cp -L /root/.local/bin/claude /usr/local/bin/claude && chmod 755 /usr/local/bin/claude",
            f"useradd -m -u {AGENT_UID} -s /bin/bash agent",
            "claude --version",
        )
    )


def sandbox_image() -> modal.Image:
    # Copied into the image so the tick can reuse it by ID, without these files.
    return (
        base_image()
        .add_local_dir(str(RUNTIME), "/opt/runtime", copy=True, ignore=["__pycache__", "*.pyc"])
        .run_commands("chmod 755 /opt/runtime/agentctl && ln -sf /opt/runtime/agentctl /usr/local/bin/agentctl")
        .add_local_dir(str(APART / "evaluator"), "/opt/apart/evaluator", copy=True,
                       ignore=["__pycache__", "*.pyc", "tests", "modal_run.py"])
        .add_local_dir(str(APART / "judge"), "/opt/apart/judge", copy=True, ignore=["__pycache__"])
        .add_local_dir(str(APART / "sprints"), "/opt/apart/sprints", copy=True)
        .run_commands("chmod -R a+rX /opt/apart && chmod 755 /opt/apart/evaluator/shim/claude /opt/apart/judge/run")
    )
