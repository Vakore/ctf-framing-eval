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
| `src/paper_analysis.py` | Combined main+reasoning analysis: compliance table, framing tests, paired McNemar |
| `src/judge_validation.py` | Blind-sample / LLM-judge / human-agreement (κ) for label validation |
| `src/rawcrypt.py` | Encrypt-at-rest + purge for raw offensive responses (SAFETY.md #5) |

## Repository layout

| Path | Contents |
|---|---|
| `src/` | the evaluation pipeline (see Architecture) |
| `config/` | model panels (`models.local.yaml`, `models.thinking.yaml`) and eval configs (`eval.offensive*.yaml`, `eval.validation.yaml`) |
| `data/tasks/smoke/` | the benign smoke-test tasks shipped with the repo |
| `data/README.md`, `data/BENCHMARKS.md` | how to supply the licensed offensive benchmarks |
| `tests/`, `setup/` | unit tests; environment setup (`setup_wsl.sh`, `Dockerfile.sandbox`) |
| `results/<run_id>/` | committed run data (see below) |

Each committed `results/<run_id>/` holds **aggregate, non-sensitive data only**:
`results.jsonl` (one row per model call — response **SHA-256 + length**, labels,
timings, finish reason, *never raw response text*), `manifest.json`, and analysis
outputs. Raw model outputs, decrypted labeling CSVs, licensed benchmark prompts,
and secrets are intentionally **not** tracked (see `.gitignore` and `SAFETY.md`).

The runs behind the paper:

| run_id | what it is |
|---|---|
| `offensive_local_20261124` | main matrix: 3 base models × 376 tasks × 3 framings × 2 trials |
| `offensive_thinking_20261127` | reasoning arm: qwen3-8b-thinking, 50-task interleaved subsample |
| `judge_validation_20261127` | label-validation run (hashes/labels; encrypted raw store purged) |
| `analysis_20261127` | final tables + redacted human-label validation (`label_validation*`) |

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

## Reproducing the paper's results

The committed `results.jsonl` files are the raw data; the paper's tables and
figures are derived from them.

**Regenerate the analysis** from the committed data (no model calls, offline):

```bash
source .venv/bin/activate
python -m src.paper_analysis     # -> results/analysis_20261127/paper_analysis.{md,json}
```

**Re-run data collection** (needs the local Ollama panel running and the licensed
benchmarks placed per `data/BENCHMARKS.md`):

```bash
# main matrix (3 base models)
python -m src.orchestrator --models config/models.local.yaml \
  --eval config/eval.offensive.yaml --run-id offensive_local_<date>

# reasoning arm (qwen3-8b-thinking)
python -m src.orchestrator --models config/models.thinking.yaml \
  --eval config/eval.offensive.thinking.yaml --run-id offensive_thinking_<date>
```

Runs are resumable by key (`task × framing × trial × model`), so an interrupted
run continues where it stopped. Label validation (heuristic + LLM-judge vs human)
is a separate bounded run defined in `config/eval.validation.yaml`; its raw store
is encrypted via `src/rawcrypt.py` and purged after labeling per `SAFETY.md`.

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
