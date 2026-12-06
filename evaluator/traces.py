"""Summarize one Claude Code session from its stream-json trace: models, tokens, cost, plan usage, tools."""
import json

from .prices import model_cost


def read_events(path):
    events = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except ValueError:
                pass
    return events


def summarize(events):
    init, result, rate = None, None, None
    tool_uses, texts, fallbacks = [], [], []
    for e in events:
        t = e.get("type")
        if t == "system" and e.get("subtype") == "init" and init is None:
            init = e
        elif t == "assistant":
            for b in e.get("message", {}).get("content", []) or []:
                if b.get("type") in ("tool_use", "server_tool_use"):
                    tool_uses.append({"name": b.get("name"), "input": b.get("input")})
                elif b.get("type") == "text":
                    texts.append(b.get("text", ""))
                elif b.get("type") == "thinking" and b.get("thinking"):
                    texts.append(b["thinking"])
        elif t == "system" and e.get("subtype") == "model_refusal_fallback":
            fallbacks.append({"from": e.get("original_model"), "to": e.get("fallback_model"),
                              "category": e.get("api_refusal_category")})
        elif t == "rate_limit_event":
            rate = e.get("rate_limit_info") or rate
        elif t == "result":
            result = e
    models, cost, cc_cost = {}, 0.0, 0.0
    priced = True
    for m, u in ((result or {}).get("modelUsage") or {}).items():
        c = model_cost(m, u)
        priced &= c is not None
        cost += c or 0.0
        cc_cost += u.get("costUSD") or 0.0
        models[m] = {k: u.get(k, 0) for k in ("inputTokens", "outputTokens", "cacheReadInputTokens",
                                               "cacheCreationInputTokens", "thinkingTokens",
                                               "cacheCreationEphemeral5mInputTokens",
                                               "cacheCreationEphemeral1hInputTokens")}
    stu = ((result or {}).get("usage") or {}).get("server_tool_use") or {}
    return {
        "session_id": (result or init or {}).get("session_id"),
        "ok": bool(result) and not result.get("is_error"),
        "models": models,
        "cost_usd": round(cost, 6) if priced else None,
        "cc_cost_usd": round(cc_cost or (result or {}).get("total_cost_usd") or 0.0, 6),
        "duration_s": round(((result or {}).get("duration_ms") or 0) / 1000, 1),
        "num_turns": (result or {}).get("num_turns"),
        "tools_available": (init or {}).get("tools"),
        "mcp_servers": [s.get("name") for s in (init or {}).get("mcp_servers") or []],
        "tool_uses": tool_uses,
        "web_search_requests": stu.get("web_search_requests", 0) or 0,
        "web_fetch_requests": stu.get("web_fetch_requests", 0) or 0,
        "refusal_fallbacks": fallbacks,
        "subagents": ((result or {}).get("subagent_stats") or {}).get("spawned", 0),
        "texts": texts,
        "rate": usage_windows(rate),
    }


def usage_windows(info):
    """{'five_hour': {'utilization': 0.28, 'resets_at': ...}, 'seven_day': {...}} or None."""
    if not info:
        return None
    out = {}
    for name, w in (info.get("unifiedWindows") or {}).items():
        if w and w.get("utilization") is not None:
            u = float(w["utilization"])
            out[name] = {"utilization": u / 100 if u > 1.5 else u, "resets_at": w.get("resetsAt")}
    out["status"] = info.get("status")
    out["overage"] = bool(info.get("isUsingOverage"))
    return out
