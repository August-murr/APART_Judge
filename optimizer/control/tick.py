"""One pass of the scheduler. Runs on Modal every 5 minutes; also callable locally."""
import os
import time

import modal

from . import sandbox as sbx
from .decide import ENDED, decide


def run_once(now=None):
    now = now or time.time()
    st = sbx.state()
    tasks = {k[5:]: t for k, t in st.items() if k.startswith("task:")}  # reading also keeps them from expiring
    wanted = []
    for i, t in tasks.items():
        if t.get("desired") != "running":
            continue
        status = sbx.run_json(i).get("status")
        if status in ENDED:  # finished: no longer a candidate
            t.update(desired="finished", changed_at=now)
            sbx.put_task(i, t)
        else:
            wanted.append(i)
    sb = sbx.alive()
    record = {"at": now, "task": None, "action": "nothing", "why": "no active task"}
    if wanted:
        task_id = max(wanted, key=lambda i: tasks[i].get("changed_at", 0))
        t = tasks[task_id]
        run = sbx.run_json(task_id)
        has_messages = run.get("status") == "waiting" and bool(_pending(task_id))
        action, why = decide(t, run, now, alive=sb is not None, has_messages=has_messages)
        record.update(task=task_id, action=action, why=why)
        if action == "hold":
            t.update(desired="held", held_reason=why, changed_at=now)
            sbx.put_task(task_id, t)
            notify(task_id, f"⚠️ Not restarting it anymore: {why}. Look at ./opt logs {task_id}, "
                            f"then continue with ./opt resume {task_id}.")
        elif action == "start":
            t["auto_starts"] = [s for s in t.get("auto_starts", []) if now - s < 3600] + [now]
            sbx.put_task(task_id, t)
            try:
                new = sbx.launch(task_id, modal.Image.from_id(st["image_id"]))
                record["sandbox"] = new.object_id
                # ./opt stop may have happened while we were starting.
                if (sbx.get_task(task_id) or {}).get("desired") != "running":
                    sbx.stop_gracefully(new)
                    record["why"] += "; stopped again: no longer wanted"
            except modal.exception.AlreadyExistsError:
                record["why"] += "; another start won the race"
    if os.environ.get("TELEGRAM_CHAT_ID"):
        send_leftovers(tasks, now, record)
    st["last_tick"] = record
    print("tick:", record, flush=True)
    return record


def notify(task_id, text):
    if os.environ.get("TELEGRAM_CHAT_ID"):
        from . import telegram
        try:
            telegram.send(f"[{task_id}] {text}")
        except Exception as e:
            print("telegram failed:", e)


def send_leftovers(tasks, now, record):
    """Messages a sandbox couldn't send before it ended; queued input for a running one."""
    from . import messages

    sb = sbx.alive()
    running = sb.get_tags().get("task") if sb else None
    for task_id, t in tasks.items():
        if now - t.get("changed_at", 0) > 2 * 86400 and t.get("desired") != "running":
            continue
        try:
            if task_id == running:
                if messages.pending(task_id):
                    record[f"delivered:{task_id}"] = messages.deliver_pending(task_id, sb)
            elif sbx.alive() is None:  # never touch an outbox a sandbox is using
                n = messages.flush_outbox(task_id)
                if n:
                    record[f"sent:{task_id}"] = n
        except Exception as e:
            print("leftover messages for", task_id, "failed:", e)


def _pending(task_id):
    from . import messages
    return messages.pending(task_id)
