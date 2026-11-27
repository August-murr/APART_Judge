"""Web endpoint on Modal.

POST /telegram  Telegram delivers your messages here (checked by a secret header and your chat ID).
POST /out       The sandbox sends Claude's messages here (checked by a token); the bot token stays here.

Telegram is for chat only: nothing here starts, stops or wakes a task.
"""
import hmac
import os
import time
from datetime import datetime, timezone

from fastapi import FastAPI, Header, HTTPException, Request

from . import messages, telegram
from . import sandbox as sbx


def current_task():
    """(task_id, task) messages go to: the active one, else the most recently changed."""
    tasks = [(k[5:], t) for k, t in sbx.state().items() if k.startswith("task:")]
    if not tasks:
        return None, None
    active = [x for x in tasks if x[1].get("desired") == "running"]
    return max(active or tasks, key=lambda x: x[1].get("changed_at", 0))


def same(a, b):
    return bool(a) and bool(b) and hmac.compare_digest(str(a), str(b))


def make_app():
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.post("/telegram")
    async def from_telegram(request: Request, x_telegram_bot_api_secret_token: str = Header(None)):
        if not same(x_telegram_bot_api_secret_token, os.environ.get("TELEGRAM_WEBHOOK_SECRET")):
            raise HTTPException(403)
        upd = await request.json()
        msg = upd.get("message") or {}
        if not same((msg.get("chat") or {}).get("id"), os.environ.get("TELEGRAM_CHAT_ID")):
            return {"ok": True, "ignored": "not your chat"}
        text = telegram.format_in(msg)
        if not text:
            telegram.send("Only text messages reach the task for now.", reply_to=msg.get("message_id"))
            return {"ok": True}
        if text.strip() == "/start":
            telegram.send("Connected. Messages here go to the active task. It never waits for your answers, "
                          "and nothing you write here starts or stops a task: use the Codespace for that.")
            return {"ok": True}

        task_id, task = current_task()
        if not task_id:
            telegram.send("There is no task yet. Start one from the Codespace.")
            return {"ok": True}
        messages.queue_inbox(task_id, upd["update_id"], text, msg.get("date") or time.time())
        sb = sbx.alive()
        if sb and sb.get_tags().get("task") == task_id:
            messages.deliver_pending(task_id, sb)
            telegram.react(msg["message_id"], "👀")
        elif task.get("desired") == "running" and not sb and sbx.run_json(task_id).get("status") == "waiting":
            # It is blocked on your answer: this is the one case a message starts a sandbox.
            import modal
            try:
                sbx.launch(task_id, modal.Image.from_id(sbx.state()["image_id"]))  # hands the message over
                telegram.react(msg["message_id"], "👀")
            except modal.exception.AlreadyExistsError:
                pass  # another message just woke it; the tick hands this one over
        elif task.get("desired") == "running":
            telegram.react(msg["message_id"], "😴")
            run = sbx.run_json(task_id)
            if run.get("resume_at") and not sbx.state().get(f"explained:{task_id}:{run['resume_at']}"):
                when = datetime.fromtimestamp(run["resume_at"], timezone.utc).strftime("%H:%M UTC")
                telegram.send(f"[{task_id}] is asleep until about {when} to keep your usage reserve. "
                              "Your messages are kept and reach it then.")
                sbx.state()[f"explained:{task_id}:{run['resume_at']}"] = True
        else:
            telegram.send(f"[{task_id}] is {task.get('desired')}, so nothing is reading this now. It is kept, and "
                          f"reaches the task if you continue it from the Codespace: ./opt resume {task_id}",
                          reply_to=msg.get("message_id"))
        return {"ok": True}

    @app.post("/out")
    async def to_telegram(request: Request, authorization: str = Header(None)):
        if not same(authorization, f"Bearer {os.environ.get('RELAY_TOKEN')}"):
            raise HTTPException(403)
        m = await request.json()
        if not all(isinstance(m.get(k), str) for k in ("task", "kind", "text", "id")):
            raise HTTPException(400)
        sent = messages.send_once(m["task"], m)
        return {"ok": True, "sent": sent}

    return app
