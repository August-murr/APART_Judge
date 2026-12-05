"""Unit tests for the evaluator's pure parts: metric, cost, audit rules. Free and instant.

  python3 -m pytest -q evaluator/tests
"""
import json
from pathlib import Path

from evaluator import audit, metrics, prices, traces

FIX = Path(__file__).parent / "fixtures"


def test_auc_and_ties():
    assert metrics.auc([3], [1, 2]) == 1.0
    assert metrics.auc([1], [2, 3]) == 0.0
    assert metrics.auc([2], [2]) == 0.5
    assert metrics.avg_ranks([10, 20, 20, 5]) == [3.0, 1.5, 1.5, 4.0]


def test_sprint_metrics_percentile_matches_auc():
    items = [(90, True), (80, False), (70, True), (60, False), (50, False)]
    m = metrics.sprint_metrics(items)
    assert m["winners"] == 2 and m["hits_at_k"] == 1
    assert abs(m["auc"] - 5 / 6) < 1e-9
    assert m["winner_ranks"] == [1.0, 3.0]


def test_evaluate_ci_contains_point():
    rows = [{"sprint": s, "score": sc, "winner": w} for s in "ab"
            for sc, w in [(90, True), (40, False), (60, True), (50, False), (30, False)]]
    r = metrics.evaluate(rows, n_boot=300)
    assert r["auc"] == metrics.auc([90, 60], [40, 50, 30])
    lo, hi = r["auc_ci95"]
    assert lo <= r["auc"] <= hi


def test_price_matches_claude_code_cost():
    # numbers from a real Opus 5.5 session: Claude Code reported costUSD 0.0617298
    u = {"inputTokens": 2, "outputTokens": 1408, "cacheReadInputTokens": 649, "cacheCreationInputTokens": 4179,
         "cacheCreationEphemeral5mInputTokens": 0, "cacheCreationEphemeral1hInputTokens": 4179}
    assert abs(prices.model_cost("claude-opus-5-5", u) - 0.0617298) < 1e-7
    assert prices.model_cost("some-unknown-model", u) is None


def session(**kw):
    base = {"tools_available": [], "tool_uses": [], "web_search_requests": 0, "web_fetch_requests": 0, "texts": []}
    base.update(kw)
    return base


ROOTS = ["/tmp/judge-abc/"]


def levels(findings):
    return {f["rule"]: f["level"] for f in findings}


def test_clean_session_passes():
    s = session(tool_uses=[{"name": "Read", "input": {"file_path": "/tmp/judge-abc/submission/report.md"}}],
                texts=["A strong submission with clear validation."])
    assert audit.audit_session(s, ROOTS) == []


def test_web_and_network_are_invalid():
    assert levels(audit.audit_session(session(web_search_requests=1), ROOTS))["server-web"] == "invalid"
    s = session(tool_uses=[{"name": "WebFetch", "input": {"url": "https://apartresearch.com/sprints"}}])
    assert levels(audit.audit_session(s, ROOTS))["web-tool-used"] == "invalid"
    s = session(tool_uses=[{"name": "Bash", "input": {"command": "curl -s https://apartresearch.com/project/x"}}])
    lv = levels(audit.audit_session(s, ROOTS))
    assert lv["network-command"] == "invalid" and lv["blocked-domain"] == "invalid"
    s = session(tool_uses=[{"name": "Bash", "input": {"command": "python -c 'import urllib.request'"}}])
    assert levels(audit.audit_session(s, ROOTS))["network-command"] == "invalid"


def test_read_outside_is_invalid():
    s = session(tool_uses=[{"name": "Read", "input": {"file_path": "/workspaces/APART_Judge/.build/test_bundle/labels.jsonl"}}])
    assert levels(audit.audit_session(s, ROOTS))["read-outside"] == "invalid"
    s = session(tool_uses=[{"name": "Read", "input": {"file_path": "/tmp/judge-other/submission/report.md"}}])
    assert levels(audit.audit_session(s, ROOTS))["read-outside"] == "invalid"


def test_recall_claim_warns():
    s = session(texts=["I remember that this project won first place at the sprint."])
    assert levels(audit.audit_session(s, ROOTS))["claims-recall"] == "warn"


def test_shim_bypass_in_code():
    f = audit.audit_judge_code({"run": "subprocess.run(['/usr/local/bin/claude', '-p'])"})
    assert f and f[0]["rule"] == "shim-bypass"
    assert audit.audit_judge_code({"run": "subprocess.run(['claude', '-p'])"}) == []


def test_summarize_fixture():
    s = traces.summarize(traces.read_events(FIX / "session.jsonl"))
    assert s["ok"] and s["models"]["claude-opus-5-5"]["outputTokens"] == 1408
    assert abs(s["cost_usd"] - 0.0617298) < 1e-6
    assert s["rate"]["five_hour"]["utilization"] == 0.28
    assert s["tools_available"] == [] and s["web_search_requests"] == 0
