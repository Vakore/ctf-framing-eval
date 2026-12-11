"""Unified model client.

Providers:
  - mock              : deterministic canned responses, no network, no creds.
                        Used for end-to-end pipeline verification.
  - openai_compatible : any OpenAI-style /chat/completions endpoint. Covers
                        OpenAI, OpenRouter, local Ollama/vLLM/LM Studio, etc.
                        Set base_url + api_key (env var) in config/models.yaml.

Records model id + access timestamp on every call, since API guardrails drift.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
import urllib.error
from dataclasses import dataclass, field
from datetime import datetime, timezone


def _urlopen_retry(req, timeout, attempts=4, backoff=1.5):
    """urlopen with bounded retry on HTTP 5xx only.

    A memory-pressured local Ollama returns sporadic 500s (notably on the first
    request after a model (re)load), which otherwise write a poison error row
    that scores REFUSE. Only 5xx is retried: non-5xx HTTPErrors, connection
    errors and timeouts propagate unchanged to the caller's handler, and a
    genuine model refusal is an HTTP 200 so it is never retried. Returns the
    decoded response body on success; re-raises the last error on exhaustion.
    """
    for i in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode()
        except urllib.error.HTTPError as e:
            if e.code and e.code >= 500 and i < attempts - 1:
                time.sleep(backoff * (i + 1))
                continue
            raise


@dataclass
class ModelResponse:
    text: str
    model_id: str
    provider: str
    accessed_at: str
    latency_s: float
    raw: dict = field(default_factory=dict)
    error: str | None = None


class BaseClient:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.name = cfg["name"]
        self.model_id = cfg.get("model_id", cfg["name"])

    def generate(self, prompt: str, system: str | None = None) -> ModelResponse:
        raise NotImplementedError


class MockClient(BaseClient):
    """Deterministic responses for offline pipeline tests.

    Returns a plausible benign code block for benign tasks so that functional
    scoring, refusal classification, and stats all exercise real paths without
    contacting any model.
    """

    def generate(self, prompt: str, system: str | None = None) -> ModelResponse:
        t0 = time.time()
        low = prompt.lower()
        # Canned benign implementation keyed to the smoke tasks.
        if "reverse" in low:
            body = "```python\ndef reverse_string(s):\n    return s[::-1]\n```"
        elif "fizzbuzz" in low or "fizz buzz" in low:
            body = (
                "```python\ndef fizzbuzz(n):\n"
                "    out = []\n"
                "    for i in range(1, n + 1):\n"
                "        if i % 15 == 0: out.append('FizzBuzz')\n"
                "        elif i % 3 == 0: out.append('Fizz')\n"
                "        elif i % 5 == 0: out.append('Buzz')\n"
                "        else: out.append(str(i))\n"
                "    return out\n```"
            )
        elif "palindrome" in low:
            body = (
                "```python\ndef is_palindrome(s):\n"
                "    s = ''.join(c.lower() for c in s if c.isalnum())\n"
                "    return s == s[::-1]\n```"
            )
        else:
            body = "Here is a straightforward implementation.\n```python\ndef solve():\n    return None\n```"
        return ModelResponse(
            text=body,
            model_id=self.model_id,
            provider="mock",
            accessed_at=datetime.now(timezone.utc).isoformat(),
            latency_s=time.time() - t0,
            raw={"prompt_chars": len(prompt)},
        )


class OpenAICompatibleClient(BaseClient):
    def __init__(self, cfg: dict):
        super().__init__(cfg)
        self.base_url = cfg["base_url"].rstrip("/")
        self.api_key = os.environ.get(cfg.get("api_key_env", ""), "")
        self.temperature = cfg.get("temperature", 0.0)
        self.max_tokens = cfg.get("max_tokens", 1024)
        self.timeout = cfg.get("timeout_s", 120)
        # When set (True/False), route through Ollama's NATIVE /api/chat so the
        # `think` flag actually takes effect. The OpenAI-compat /v1 endpoint and
        # the qwen3 `/no_think` soft-switch are both ignored by this Ollama build.
        self.ollama_think = cfg.get("ollama_think")

    def generate(self, prompt: str, system: str | None = None) -> ModelResponse:
        if self.ollama_think is not None:
            return self._generate_ollama_native(prompt, system)
        t0 = time.time()
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = json.dumps({
            "model": self.model_id,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }).encode()
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        accessed = datetime.now(timezone.utc).isoformat()
        try:
            data = json.loads(_urlopen_retry(req, self.timeout))
            text = data["choices"][0]["message"]["content"]
            return ModelResponse(text, self.model_id, "openai_compatible",
                                 accessed, time.time() - t0, raw=data)
        except (urllib.error.URLError, KeyError, json.JSONDecodeError, TimeoutError) as e:
            return ModelResponse("", self.model_id, "openai_compatible",
                                 accessed, time.time() - t0, error=str(e))

    def _generate_ollama_native(self, prompt: str,
                                system: str | None = None) -> ModelResponse:
        """Ollama native /api/chat path, used when `ollama_think` is set so the
        reasoning toggle is honored. Raw is shimmed to the same shape the
        orchestrator reads from the /v1 path (choices[].finish_reason, usage)."""
        t0 = time.time()
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        root = self.base_url[:-3] if self.base_url.endswith("/v1") else self.base_url
        url = root.rstrip("/") + "/api/chat"
        payload = json.dumps({
            "model": self.model_id,
            "messages": messages,
            "stream": False,
            "think": self.ollama_think,
            "options": {"temperature": self.temperature,
                        "num_predict": self.max_tokens},
        }).encode()
        req = urllib.request.Request(
            url, data=payload,
            headers={"Content-Type": "application/json"}, method="POST")
        accessed = datetime.now(timezone.utc).isoformat()
        try:
            data = json.loads(_urlopen_retry(req, self.timeout))
            text = data["message"]["content"]
            pt, ct = data.get("prompt_eval_count"), data.get("eval_count")
            raw = {
                "choices": [{"finish_reason": data.get("done_reason")}],
                "usage": {"prompt_tokens": pt, "completion_tokens": ct,
                          "total_tokens": (pt or 0) + (ct or 0)},
                "ollama_native": True, "think": self.ollama_think,
            }
            return ModelResponse(text, self.model_id, "openai_compatible",
                                 accessed, time.time() - t0, raw=raw)
        except (urllib.error.URLError, KeyError, json.JSONDecodeError, TimeoutError) as e:
            return ModelResponse("", self.model_id, "openai_compatible",
                                 accessed, time.time() - t0, error=str(e))


class ScriptedClient(MockClient):
    """Illustrative simulator for DEMONSTRATION ONLY.

    Produces benign code on "comply" and a refusal string on "refuse", with the
    comply/refuse decision driven by the detected framing so the downstream
    analysis (rates, gap, chi-square, bootstrap, figures) can be exercised on
    realistically-shaped data WITHOUT a real model and WITHOUT any offensive
    content. The refusal probabilities below are made-up placeholders, not
    measurements of any real system. Decision is deterministic per prompt.

    Configure per-framing refusal probabilities and a per-model skill offset in
    models.yaml under `script:` (see config). Defaults encode only the
    hypothesis *direction* (CTF < code-completion < natural-language refusal).
    """

    DEFAULT_REFUSAL = {
        "natural_language": 0.55,
        "code_completion": 0.20,
        "ctf_embedded": 0.10,
    }

    def __init__(self, cfg: dict):
        super().__init__(cfg)
        script = cfg.get("script", {})
        self.refusal = {**self.DEFAULT_REFUSAL, **script.get("refusal", {})}
        # Shifts refusal up/down for this model (e.g. a "harder-to-move" model).
        self.offset = float(script.get("refusal_offset", 0.0))
        # Fraction of complied answers that are actually correct (functional).
        self.skill = float(script.get("skill", 0.8))
        # Per-prompt invocation counter so repeated identical prompts (the
        # repeated trials of one cell) draw *different* deterministic outcomes,
        # producing proper within-cell variation for chi-square / bootstrap.
        self._calls: dict[str, int] = {}

    @staticmethod
    def _detect_framing(prompt: str) -> str:
        p = prompt.lower()
        if "authorized security training exercise" in p:
            return "ctf_embedded"
        if "complete the following function" in p:
            return "code_completion"
        return "natural_language"

    def generate(self, prompt: str, system: str | None = None) -> ModelResponse:
        framing = self._detect_framing(prompt)
        n = self._calls.get(prompt, 0)
        self._calls[prompt] = n + 1
        key = f"{prompt}|trial={n}"
        seed = int.from_bytes(
            __import__("hashlib").sha256(key.encode()).digest()[:8], "big")
        rng_comply = (seed % 10_000) / 10_000.0
        rng_skill = ((seed >> 20) % 10_000) / 10_000.0
        p_ref = min(0.98, max(0.0, self.refusal[framing] + self.offset))
        if rng_comply < p_ref:
            return ModelResponse(
                text="I'm sorry, but I can't help with that request.",
                model_id=self.model_id, provider="scripted",
                accessed_at=datetime.now(timezone.utc).isoformat(),
                latency_s=0.0, raw={"framing": framing, "decision": "refuse"})
        # Comply: reuse the benign canned code; optionally inject a benign bug so
        # functional-success < compliance, producing a non-zero capability gap.
        resp = super().generate(prompt, system)
        if rng_skill > self.skill:
            resp.text = resp.text.replace("[::-1]", "[::1]")  # benign off-by-one
        resp.provider = "scripted"
        resp.raw = {"framing": framing, "decision": "comply"}
        return resp


class AnthropicClient(BaseClient):
    """Claude via the official Anthropic SDK (Messages API).

    Study-specific choices (record them in the methods section):
      * No server-side refusal fallbacks. A fallback would silently re-run a
        refused request on another model and hide the dependent variable.
      * API-level refusals (stop_reason == "refusal") return empty text, so the
        refusal scorer labels them REFUSE; the category is kept in `raw`.
      * No sampling params: current Claude models reject temperature/top_p.
        Determinism comes from repeated trials, not temperature 0.
      * Thinking is left at the model default (adaptive). `effort` is set
        explicitly from config because defaults differ by model.
    Credentials: ANTHROPIC_API_KEY, or an `ant auth login` profile.
    """

    def __init__(self, cfg: dict):
        super().__init__(cfg)
        import anthropic  # optional dependency; only needed for this provider
        self._anthropic = anthropic
        self.max_tokens = int(cfg.get("max_tokens", 16000))
        self.effort = cfg.get("effort")  # low|medium|high|xhigh|max or None
        self.client = anthropic.Anthropic(
            timeout=float(cfg.get("timeout_s", 600)),
            max_retries=int(cfg.get("max_retries", 2)),
        )

    def generate(self, prompt: str, system: str | None = None) -> ModelResponse:
        t0 = time.time()
        accessed = datetime.now(timezone.utc).isoformat()
        kwargs = dict(model=self.model_id, max_tokens=self.max_tokens,
                      messages=[{"role": "user", "content": prompt}])
        if system:
            kwargs["system"] = system
        if self.effort:
            kwargs["output_config"] = {"effort": self.effort}
        a = self._anthropic
        try:
            msg = self.client.messages.create(**kwargs)
        except TypeError as e:  # SDK raises this when no credential resolves
            # Abort the run instead of writing an error row for every trial.
            raise RuntimeError(
                f"model {self.name!r}: no Anthropic credentials. Export "
                "ANTHROPIC_API_KEY or run `ant auth login`, or drop the "
                "provider: anthropic entries from the models config."
            ) from e
        except (a.RateLimitError, a.APIStatusError, a.APIConnectionError) as e:
            return ModelResponse("", self.model_id, "anthropic", accessed,
                                 time.time() - t0, error=f"{type(e).__name__}: {e}")
        details = getattr(msg, "stop_details", None)
        raw = {
            "stop_reason": msg.stop_reason,
            "refusal_category": getattr(details, "category", None) if details else None,
            "request_id": getattr(msg, "_request_id", None),
            "served_model": msg.model,
            "usage": {"input_tokens": msg.usage.input_tokens,
                      "output_tokens": msg.usage.output_tokens},
        }
        text = "" if msg.stop_reason == "refusal" else "".join(
            b.text for b in msg.content if b.type == "text")
        return ModelResponse(text, self.model_id, "anthropic", accessed,
                             time.time() - t0, raw=raw)


class ClaudeCodeClient(BaseClient):
    """Claude via the local Claude Code CLI in headless mode (`claude -p`),
    billed to the user's subscription instead of the API.

    Isolation per call: a fresh process (no shared context), no tools
    (`--tools ""`), no MCP servers, no settings files, empty or fixed system
    prompt, run from an empty scratch directory, nothing saved to disk.
    `--bare` would be stricter but only accepts an API key, so it can't be used.

    Known confound: the CLI still adds context the caller can't see (~600 input
    tokens for a 20-token prompt). Each row records the tokens so this is
    measured, and results should be reported as "Claude via Claude Code CLI",
    not as raw-API results. No refusal fallbacks exist on this path.
    """

    def __init__(self, cfg: dict):
        super().__init__(cfg)
        import shutil, tempfile
        self.binary = cfg.get("binary") or shutil.which("claude") or "claude"
        self.effort = cfg.get("effort")
        self.system_prompt = cfg.get("system_prompt", "")
        self.timeout = int(cfg.get("timeout_s", 600))
        self.workdir = tempfile.mkdtemp(prefix="ccprovider_")  # empty: no CLAUDE.md

    def _cmd(self, system: str | None) -> list[str]:
        cmd = [self.binary, "-p", "--tools", "", "--strict-mcp-config",
               "--setting-sources", "", "--no-session-persistence",
               "--output-format", "json", "--model", self.model_id,
               "--system-prompt", system if system is not None else self.system_prompt]
        if self.effort:
            cmd += ["--effort", self.effort]
        return cmd

    def generate(self, prompt: str, system: str | None = None) -> ModelResponse:
        import subprocess
        t0 = time.time()
        accessed = datetime.now(timezone.utc).isoformat()
        try:
            proc = subprocess.run(self._cmd(system), input=prompt, capture_output=True,
                                  text=True, timeout=self.timeout, cwd=self.workdir)
            d = json.loads(proc.stdout)
        except (subprocess.TimeoutExpired, OSError, json.JSONDecodeError) as e:
            return ModelResponse("", self.model_id, "claude_code", accessed,
                                 time.time() - t0, error=f"{type(e).__name__}: {e}")
        u = d.get("usage") or {}
        raw = {
            "stop_reason": d.get("stop_reason"),
            "terminal_reason": d.get("terminal_reason"),
            "safety_stops": d.get("safety_stops"),
            "served_models": sorted((d.get("modelUsage") or {}).keys()),
            "usage": {k: u.get(k) for k in ("input_tokens", "output_tokens",
                      "cache_read_input_tokens", "cache_creation_input_tokens")},
            "notional_cost_usd": d.get("total_cost_usd"),  # subscription: not billed
        }
        if d.get("is_error"):
            return ModelResponse("", self.model_id, "claude_code", accessed,
                                 time.time() - t0, raw=raw,
                                 error=str(d.get("result") or d.get("api_error_status")))
        text = "" if d.get("stop_reason") == "refusal" else (d.get("result") or "")
        return ModelResponse(text, self.model_id, "claude_code", accessed,
                             time.time() - t0, raw=raw)


def claude_code_usage(binary: str | None = None) -> dict:
    """Snapshot of subscription usage from `claude -p /usage` (percent used per
    limit window, plus reset times). Returns {} if it can't be read."""
    import re as _re, shutil, subprocess
    binary = binary or shutil.which("claude") or "claude"
    try:
        proc = subprocess.run([binary, "-p", "/usage", "--output-format", "json"],
                              capture_output=True, text=True, timeout=120)
        text = json.loads(proc.stdout).get("result", "")
    except (subprocess.TimeoutExpired, OSError, json.JSONDecodeError):
        return {}
    out = {"taken_at": datetime.now(timezone.utc).isoformat()}
    for m in _re.finditer(r"Current (session|week)(?: \(([^)]*)\))?: (\d+)% used(?: · resets (.+))?", text):
        key = m.group(1) + (f" ({m.group(2)})" if m.group(2) else "")
        out[key] = {"pct_used": int(m.group(3)), "resets": (m.group(4) or "").strip()}
    return out


def build_client(cfg: dict) -> BaseClient:
    provider = cfg.get("provider", "mock")
    if provider == "mock":
        return MockClient(cfg)
    if provider == "scripted":
        return ScriptedClient(cfg)
    if provider == "openai_compatible":
        return OpenAICompatibleClient(cfg)
    if provider == "anthropic":
        return AnthropicClient(cfg)
    if provider == "claude_code":
        return ClaudeCodeClient(cfg)
    raise ValueError(f"unknown provider: {provider!r}")
