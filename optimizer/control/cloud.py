"""The part that lives on Modal. Deployed by ./opt setup.

- tick: every 5 minutes, restarts the active task when due and sends leftover messages.
- web: Telegram webhook and the sandbox's message relay.
"""
import modal

from . import image as names

app = modal.App(names.APP)

base = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("modal==1.6.4", "fastapi[standard]")
    .add_local_python_source("control")
)
# Always exists: ./opt setup creates it empty, ./opt telegram fills it in.
telegram_secret = modal.Secret.from_name(names.TELEGRAM_SECRET)


@app.function(image=base, schedule=modal.Cron("*/5 * * * *"), timeout=240, cpu=0.25, memory=256,
              secrets=[telegram_secret])
def tick():
    from .tick import run_once

    run_once()


@app.function(image=base, timeout=120, cpu=0.25, memory=256, secrets=[telegram_secret])
@modal.concurrent(max_inputs=20)
@modal.asgi_app()
def web():
    from .web import make_app

    return make_app()
