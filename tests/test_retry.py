from safety.retry import with_retry_fallback
from schema.agent_io import ToolResult


def test_returns_result_on_success():
    res = with_retry_fallback(lambda: ToolResult(ok=True, output="done"), retries=2)
    assert res.ok and res.output == "done"


def test_retries_then_uses_fallback():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        raise TimeoutError("boom")

    res = with_retry_fallback(flaky, retries=2,
                              fallback=lambda: ToolResult(ok=True, output="fallback"))
    assert calls["n"] == 3                # initial + 2 retries
    assert res.ok and res.method == "fallback"


def test_failure_never_raises_and_reports_degraded():
    def always_fail():
        raise RuntimeError("service down")

    res = with_retry_fallback(always_fail, retries=1, label="drug_interaction")
    assert res.ok is False                # a failed call is NEVER reported as success
    assert res.method == "degraded"
    assert "drug_interaction" in (res.error or "")
