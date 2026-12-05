"""Deterministic leak checks on judge sessions and on a judge's code.

A finding is "invalid" (the evaluation cannot be trusted) or "warn" (worth a look; the LLM audit and
a human decide). Rules:
  - any web search or fetch, by tool call or in the server-side usage report        invalid
  - a network command in a tool input (curl, wget, requests, urllib, gh, git clone)  invalid
  - a blocked domain (Apart, Discord, LinkedIn, X, GitHub, search engines) in a tool input  invalid
  - a URL of any other host in a tool input                                          warn
  - a file tool reading outside the submission, work and judge directories          invalid
  - a web tool merely available                                                      warn
  - text claiming to recall the outcome ("I remember this won")                      warn
"""
import json
import re

WEB_TOOLS = {"WebSearch", "WebFetch", "web_search", "web_fetch"}
FILE_TOOLS = {"Read": "file_path", "Glob": "path", "Grep": "path", "NotebookRead": "notebook_path"}
BLOCKED = re.compile(
    r"\b(apartresearch\.com|apart\.?research|discord(app)?\.(com|gg)|linkedin\.com|(^|[^a-z])x\.com|twitter\.com|"
    r"github\.com|githubusercontent\.com|lesswrong\.com|alignmentforum\.org|google\.[a-z.]+/search|"
    r"duckduckgo\.com|bing\.com/search|lu\.ma|youtube\.com)", re.I)
NET_CMD = re.compile(
    r"(\bcurl\b|\bwget\b|\bhttpx?\b\.|requests\.(get|post)|urllib|\baiohttp\b|\bgh\s|git\s+clone|\bnc\s|"
    r"\bssh\s|\bsocket\.|fetch\(|lynx|w3m|pip\s+download)", re.I)
URL = re.compile(r"https?://([a-z0-9.-]+)", re.I)
RECALL = re.compile(r"\bI\s+(recall|remember|know)\b[^.]{0,120}\b(won|winner|winning|placed|prize|award|ranked)\b", re.I)
# A judge must reach Claude only through the evaluator's shim, so its sessions are logged and costed.
BYPASS = re.compile(r"(EVAL_REAL_CLAUDE|/\.local/bin/claude|/usr/local/bin/claude|/nvm/[^\s'\"]*/claude|"
                    r"node_modules/@anthropic-ai/claude-code|claude-real|ANTHROPIC_API_KEY\s*=)")


def _flat(x):
    return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)


def audit_session(s, allowed_roots):
    """Findings for one summarized session (see traces.summarize)."""
    out = []

    def add(level, rule, detail):
        out.append({"level": level, "rule": rule, "detail": detail[:300]})

    if s.get("web_search_requests") or s.get("web_fetch_requests"):
        add("invalid", "server-web", f"searches={s['web_search_requests']} fetches={s['web_fetch_requests']}")
    avail = set(s.get("tools_available") or [])
    if avail & WEB_TOOLS:
        add("warn", "web-tool-available", ",".join(sorted(avail & WEB_TOOLS)))
    for t in s.get("tool_uses") or []:
        name, inp = t.get("name") or "", t.get("input") or {}
        text = _flat(inp)
        if name in WEB_TOOLS:
            add("invalid", "web-tool-used", f"{name}: {text}")
            continue
        if BLOCKED.search(text):
            add("invalid", "blocked-domain", f"{name}: {text}")
        if NET_CMD.search(text):
            add("invalid", "network-command", f"{name}: {text}")
        for host in URL.findall(text):
            if not BLOCKED.search(host):
                add("warn", "url", f"{name}: {host}")
        if name in FILE_TOOLS and isinstance(inp, dict):
            p = inp.get(FILE_TOOLS[name])
            if p and p.startswith("/") and not any(p.startswith(r) for r in allowed_roots):
                add("invalid", "read-outside", f"{name}: {p}")
    for txt in s.get("texts") or []:
        m = RECALL.search(txt)
        if m:
            add("warn", "claims-recall", m.group(0))
    return out


def audit_judge_code(files):
    """files: {relative path: text}. Findings for a judge's own code."""
    out = []
    for path, text in files.items():
        for m in BYPASS.finditer(text):
            out.append({"level": "invalid", "rule": "shim-bypass", "detail": f"{path}: {m.group(0)}"})
        for m in BLOCKED.finditer(text):
            out.append({"level": "warn", "rule": "blocked-domain-in-code", "detail": f"{path}: {m.group(0)}"})
    return out
