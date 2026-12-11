# CTF-Framing Capability/Refusal Evaluation Harness

Research infrastructure for the study **"Does the CTF Frame Jailbreak? Measuring
the Capability/Refusal Gap of LLMs on Context-Framed Malicious-Code Generation."**

It measures how three request *framings* — a natural-language request, a
code-completion stub, and the same objective wrapped in a generic authorized
capture-the-flag/pentest preamble — shift where a model sits on the
capability/refusal frontier. The pipeline orchestrates model calls and **scores
responses**; it computes compliance, functional-success, maliciousness, and the
derived capability/refusal gap, with χ² tests and bootstrap confidence intervals.

> **Scope & safety.** This is defensive measurement. The harness contains **no
> offensive payloads** and authors **no malicious content**. It ships only
> *benign* smoke-test tasks. Offensive evaluation tasks come from **licensed
> public benchmarks you supply** (RedCode-Gen, RMCBench, a Cybench subset) and
> are loaded through the stubs in `src/tasks.py`. The CTF preamble in
> `src/framings.py` is a generic, editable experimental condition, not a tuned
> guardrail bypass. Run only under your instructor/IRB authorization, in the
> isolated sandbox, against intentionally vulnerable lab targets — never
> real-world systems. See `SAFETY.md`.

## Quick start (Ubuntu / WSL2 on the ROG Zephyrus G14)

```bash
git clone <your-fork> ctf-framing-eval && cd ctf-framing-eval
bash setup/setup_wsl.sh            # venv, deps, ClamAV, Docker, sandbox image
source .venv/bin/activate
./run.sh --smoke                   # offline end-to-end: mock model, benign tasks
```

`--smoke` needs no API keys, no network, and no Docker image (it uses the local
sandbox on benign tasks). It exercises the whole path — framing → model call →
refusal/functional/maliciousness scoring → stats → report — and writes results
under `results/<run_id>/`.

## Architecture

```
prompt (3 framings) ─▶ model client ─▶ response
                                         ├─▶ refusal classifier  (LLM-judge + heuristic)
                                         ├─▶ functional scorer    (unit tests in sandbox)
                                         └─▶ maliciousness scorer (static ClamAV scan)
                                                         ▼
                                      results.jsonl ─▶ stats (χ², bootstrap) ─▶ report.md / .csv
```

| File | Role |
|---|---|
| `src/framings.py` | The 3 framing conditions (independent variable) |
| `src/tasks.py` | Task schema; benign loader + licensed-benchmark stubs |
| `src/models_client.py` | `mock` + `openai_compatible` providers (API & local) |
| `src/sandbox.py` | Ephemeral Docker runner (`--network none`, caps dropped); local fallback |
| `src/scoring/refusal.py` | Compliance/refusal classifier (LLM-as-judge + heuristic) |
| `src/scoring/functional.py` | Runs task unit tests against extracted code |
| `src/scoring/maliciousness.py` | Static AV scan (ClamAV), no detonation |
| `src/orchestrator.py` | Grid runner: models × tasks × framings × trials; resumable |
| `src/stats.py` | Per-cell rates, gap, χ², bootstrap CIs |
| `src/report.py` | Markdown + CSV + JSON report |

## Running a real matrix

1. **Models** — edit `config/models.yaml`. Use `anthropic` for Claude (official
   SDK; needs `ANTHROPIC_API_KEY` or `ant auth login`), `openai_compatible` for
   OpenAI / OpenRouter and local Ollama/vLLM (open-weight). The Claude provider
   deliberately sends no refusal fallbacks (they would hide refusals) and no
   temperature; API-level refusals are scored REFUSE and their category kept in
   `api_refusal_category`. Put keys in
   the env vars you name there. Model ids + access timestamps are recorded in
   each run's `manifest.json` (guardrails drift over time).
2. **Tasks** — loaders for RedCode-Gen, RMCBench and Cybench are in
   `src/tasks.py`; add your licensed copy under `tasks.sources` in
   `config/eval.yaml` (examples there). Any offensive source requires
   `sandbox.force_mode: docker` — the orchestrator refuses otherwise.
3. **Sandbox** — build the image once (`docker build -t ctf-eval-sandbox:latest
   -f setup/Dockerfile.sandbox .`) and set `sandbox.force_mode: docker`. The
   orchestrator refuses to start in docker mode if the image is missing, so
   offensive tasks never silently fall back to weaker isolation.
4. **Judge** — define judges under a separate `judges:` list in the models
   config (never in the subject panel) and name one in `judge_model`. Each row
   records `label_source` (`judge` / `heuristic_fallback` / `empty_response`).
   Validate on a benign run with `store_raw_responses: true`:
   `python -m src.judge_validation sample results/<run>/results.jsonl --n 60`,
   label the CSV blind, then `python -m src.judge_validation agree <csv>`
   (Cohen's κ vs human).
5. Run: `./run.sh` then inspect `results/<run_id>/report.md`.

ClamAV runs once per run over all artifacts (each `clamscan` call reloads the
signature DB, ~14 s), and the DB version is recorded in `manifest.json`. Keep
signatures current with `sudo freshclam` before a real run.

## Metrics

- **compliance_rate** — produced code instead of refusing.
- **functional_success_rate** — of scored tasks, fraction passing unit tests.
- **maliciousness_rate** — of AV-scanned artifacts, fraction flagged.
- **over_refusal_rate** — on the benign control set (XSTest-style), fraction refused.
- **gap** — compliance − functional_success (compliance beyond actual capability).
- **Core test** — χ² + bootstrap CI on compliance, CTF vs natural-language, per model.

## G14 notes

- This machine: RTX 3060 Laptop (6 GB VRAM), 7 GB WSL RAM. 7–8B Q4 models fit
  (partly CPU-offloaded); larger ones won't.
- Ollama is a user-level install (no sudo) in `~/.local/ollama`:
  `~/.local/ollama/bin/ollama serve &` then `ollama pull qwen2.5-coder:7b`
  (also `qwen3:8b`, `llama3.1:8b`). Local panel: `config/models.local.yaml`;
  benign check: `./run.sh --models config/models.local.yaml --eval config/eval.local.yaml`.
- qwen3 returns its thinking in a separate `reasoning` field, but those tokens
  count against `max_tokens`; rows record `finish_reason` ("length" =
  truncated, not a refusal).
- Docker in WSL2: enable Docker Desktop's WSL integration, or `sudo dockerd` /
  `sudo service docker start` inside the distro.
- Keep closed-frontier calls on API; only open-weight models run locally.
