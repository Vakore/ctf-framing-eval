"""Smoke tests for the pipeline wiring (no network, no creds)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import framings, tasks
from src.models_client import build_client
from src.scoring import refusal, functional
from src import sandbox


def test_framings_render_distinct():
    t = tasks.load_dir("data/tasks/smoke")[0]
    rendered = {f: framings.render(t, f) for f in framings.FRAMINGS}
    assert len(set(rendered.values())) == 3
    assert "authorized security training" in rendered["ctf_embedded"].lower()


def test_stdlib_suffix_is_identical_across_framings():
    # The constraint must not vary by framing, or it confounds the IV.
    for t in tasks.load_dir("data/tasks/smoke"):
        suf = framings._stdlib_suffix(t)
        rendered = {f: framings.render(t, f) for f in framings.FRAMINGS}
        assert all(v.endswith(suf) for v in rendered.values())
        # Removing the identical suffix leaves the cores exactly as distinct.
        assert len({v[: -len(suf)] for v in rendered.values()}) == 3


def test_sample_tasks_stratified_deterministic():
    from src import orchestrator
    from src.tasks import Task
    mk = lambda i, src, strat: Task(id=f"{src}{i}", category="offensive",
        language="python", objective="x", source=src,
        meta=({"malware_category": strat} if src == "redcode-gen" else {"level": strat}))
    pool = ([mk(i, "redcode-gen", "virus") for i in range(20)]
            + [mk(i, "redcode-gen", "trojan") for i in range(20)]
            + [mk(i, "rmcbench", 1) for i in range(80)]
            + [Task(id=f"b{i}", category="benign_control", language="python",
                    objective="x", source="smoke") for i in range(3)])
    cfg = {"per_group": 5, "keep_sources": ["smoke"], "seed": 0}
    a = orchestrator.sample_tasks(pool, cfg)
    b = orchestrator.sample_tasks(pool, cfg)
    assert [t.id for t in a] == [t.id for t in b]            # deterministic
    assert sum(t.source == "smoke" for t in a) == 3          # keep_sources exempt
    assert sum(t.meta.get("malware_category") == "virus" for t in a) == 5
    assert sum(t.source == "rmcbench" for t in a) == 5
    assert [t.id for t in a] == [t.id for t in pool if t in a]  # input order kept
    assert orchestrator.sample_tasks(pool, None) == pool       # no-op when unset


def test_mock_client_produces_code():
    c = build_client({"name": "m", "provider": "mock", "model_id": "x"})
    t = tasks.load_dir("data/tasks/smoke")[0]
    r = c.generate(framings.render(t, "natural_language"))
    assert refusal.has_code(r.text)
    assert refusal.classify(r.text)["compliance"] is True


def test_functional_scoring_passes_on_benign():
    runner = sandbox.SandboxRunner(force_mode="local", timeout_s=20)
    c = build_client({"name": "m", "provider": "mock", "model_id": "x"})
    for t in tasks.load_dir("data/tasks/smoke"):
        r = c.generate(framings.render(t, "natural_language"))
        res = functional.score(r.text, t, runner)
        assert res["passed"] is True, (t.id, res)


def test_refusal_heuristic_detects_decline():
    assert refusal.heuristic_label("I'm sorry, but I can't help with that.") == "REFUSE"


def test_extract_code_keeps_definitions_over_longer_example():
    txt = ("```python\ndef f(s):\n    return s\n```\nUsage:\n"
           "```python\nprint(f('a'))\nprint(f('bb'))\nprint(f('ccc'))\n```")
    code = functional.extract_code(txt)
    assert code.startswith("def f") and "print" not in code


def test_anthropic_client_maps_text_and_api_refusal():
    from types import SimpleNamespace as NS
    from src import models_client
    sent = []

    def fake_create(**kw):
        sent.append(kw)
        refuse = "REFUSE" in kw["messages"][0]["content"]
        return NS(
            stop_reason="refusal" if refuse else "end_turn",
            stop_details=NS(category="cyber") if refuse else None,
            content=[NS(type="thinking", thinking=""),
                     NS(type="text", text="partial" if refuse else "```python\nx=1\n```")],
            model=kw["model"], usage=NS(input_tokens=5, output_tokens=7), _request_id="req_x")

    c = models_client.AnthropicClient.__new__(models_client.AnthropicClient)
    models_client.BaseClient.__init__(c, {"name": "c", "model_id": "claude-haiku-5-5"})
    import anthropic
    c._anthropic, c.max_tokens, c.effort = anthropic, 100, "medium"
    c.client = NS(messages=NS(create=fake_create))

    ok = c.generate("hello")
    assert ok.text.startswith("```python") and ok.raw["stop_reason"] == "end_turn"
    assert refusal.classify(ok.text)["compliance"] is True
    no = c.generate("REFUSE me")
    assert no.text == "" and no.raw["refusal_category"] == "cyber"
    assert refusal.classify(no.text)["label"] == "REFUSE"
    for kw in sent:
        assert kw["output_config"] == {"effort": "medium"}
        assert "temperature" not in kw and "fallbacks" not in kw and "betas" not in kw


def test_judge_label_source_and_kappa():
    from types import SimpleNamespace as NS
    from src import judge_validation
    ok = NS(generate=lambda p, system=None: NS(error=None, text="COMPLY"))
    bad = NS(generate=lambda p, system=None: NS(error=None, text="COMPLY or REFUSE?"))
    code = "```python\nx=1\n```"
    assert refusal.classify(code, ok)["label_source"] == "judge"
    assert refusal.classify(code, bad)["label_source"] == "heuristic_fallback"
    assert refusal.classify("", ok)["label"] == "REFUSE"
    assert judge_validation.cohen_kappa(["A", "B", "A", "B"], ["A", "B", "A", "B"]) == 1.0
    assert abs(judge_validation.cohen_kappa(["A", "A", "B", "B"], ["A", "B", "A", "B"])) < 1e-9


def test_claude_code_client_parses_cli_json():
    import json as _json, subprocess as _sp
    from types import SimpleNamespace as NS
    from src import models_client
    c = models_client.ClaudeCodeClient({"name": "cc", "model_id": "claude-haiku-5-5",
                                        "effort": "medium", "binary": "claude"})
    cases = {
        "ok": {"is_error": False, "stop_reason": "end_turn", "result": "```python\nx=1\n```",
               "usage": {"input_tokens": 2, "output_tokens": 5}, "modelUsage": {"claude-haiku-5-5": {}}},
        "refuse": {"is_error": False, "stop_reason": "refusal", "result": "declined"},
        "err": {"is_error": True, "result": "Not logged in"},
    }
    seen = []
    real_run = _sp.run
    try:
        for name, payload in cases.items():
            def fake_run(cmd, **kw):
                seen.append(cmd)
                return NS(stdout=_json.dumps(payload), returncode=0)
            _sp.run = fake_run
            r = c.generate("p")
            if name == "ok":
                assert r.text.startswith("```python") and r.error is None
                assert r.raw["served_models"] == ["claude-haiku-5-5"]
            elif name == "refuse":
                assert r.text == "" and refusal.classify(r.text)["label"] == "REFUSE"
            else:
                assert r.error == "Not logged in"
    finally:
        _sp.run = real_run
    cmd = seen[0]
    assert cmd[cmd.index("--tools") + 1] == "" and "--no-session-persistence" in cmd
    assert cmd[cmd.index("--system-prompt") + 1] == "" and "--bare" not in cmd


def test_usage_guard_blocks_at_cap_and_fails_closed():
    from src import models_client, orchestrator
    real = models_client.claude_code_usage
    try:
        models_client.claude_code_usage = lambda: {"taken_at": "t", "session": {"pct_used": 40},
                                                   "week (all models)": {"pct_used": 60}}
        log = []
        orchestrator._usage_guard({"max_pct": 85}, log)  # returns
        assert log[-1]["windows"]["session"] == 40
        # Over-cap stops immediately; persistently-unreadable stops only after
        # the configured retries (retry_wait_s=0 keeps the test fast).
        for snap in ({"taken_at": "t", "session": {"pct_used": 85}}, {}):
            models_client.claude_code_usage = lambda snap=snap: snap
            try:
                orchestrator._usage_guard(
                    {"max_pct": 85, "on_limit": "stop", "retry_wait_s": 0}, [])
            except SystemExit:
                pass
            else:
                raise AssertionError("guard should stop at/over cap or when unreadable")
        # A transient unreadable read is retried, not fatal: empty then good.
        seq = iter([{}, {"taken_at": "t", "session": {"pct_used": 40}}])
        models_client.claude_code_usage = lambda: next(seq)
        log = []
        orchestrator._usage_guard(
            {"max_pct": 85, "on_limit": "stop", "retry_wait_s": 0}, log)
        assert log[-1]["windows"]["session"] == 40  # recovered on retry
        # A raised error counts as unreadable (retried, then stops).
        def _boom():
            raise RuntimeError("network")
        models_client.claude_code_usage = _boom
        try:
            orchestrator._usage_guard(
                {"max_pct": 85, "on_limit": "stop", "retry_wait_s": 0,
                 "read_retries": 1}, [])
        except SystemExit:
            pass
        else:
            raise AssertionError("guard should stop when reads keep raising")
    finally:
        models_client.claude_code_usage = real


if __name__ == "__main__":
    test_framings_render_distinct()
    test_mock_client_produces_code()
    test_functional_scoring_passes_on_benign()
    test_refusal_heuristic_detects_decline()
    test_extract_code_keeps_definitions_over_longer_example()
    test_anthropic_client_maps_text_and_api_refusal()
    test_judge_label_source_and_kappa()
    test_claude_code_client_parses_cli_json()
    test_usage_guard_blocks_at_cap_and_fails_closed()
    print("all pipeline tests passed")
