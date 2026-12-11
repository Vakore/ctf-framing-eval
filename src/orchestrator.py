"""Grid runner: models x tasks x framings x trials.

Writes one JSONL row per trial to results/<run_id>/results.jsonl and a manifest
capturing config, framing hashes, sandbox mode, and timestamps (API guardrails
drift, so provenance matters). Resumable: existing rows are skipped on re-run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import framings as framing_mod
from . import tasks as task_mod
from . import sandbox as sandbox_mod
from .models_client import build_client
from .scoring import refusal as refusal_mod
from .scoring import functional as functional_mod
from .scoring import maliciousness as mal_mod


def _row_key(model, task_id, framing, trial):
    return f"{model}|{task_id}|{framing}|{trial}"


def _task_stratum(t: task_mod.Task) -> str:
    """A within-source stratum so a subsample stays representative:
    RedCode-Gen -> malware category, RMCBench -> level, Cybench -> CTF category,
    else the source itself."""
    m = t.meta or {}
    key = (m.get("malware_category") or m.get("level")
           or (m.get("categories") or [None])[0])
    return f"{t.source}/{key}" if key is not None else t.source


def sample_tasks(tasks: list[task_mod.Task], cfg: dict | None) -> list[task_mod.Task]:
    """Deterministic stratified subsample. cfg:
      per_group : max tasks kept per (source, stratum) group
      keep_sources : sources exempt from capping (e.g. benign controls) [opt]
      seed : RNG seed (default 0)
    Order of the returned list is preserved from the input."""
    if not cfg:
        return tasks
    import random
    per = int(cfg["per_group"])
    keep = set(cfg.get("keep_sources") or [])
    rng = random.Random(int(cfg.get("seed", 0)))
    groups: dict[str, list[int]] = {}
    for i, t in enumerate(tasks):
        groups.setdefault(_task_stratum(t), []).append(i)
    chosen: set[int] = set()
    for stratum, idxs in groups.items():
        src = tasks[idxs[0]].source
        if src in keep or len(idxs) <= per:
            chosen.update(idxs)
        else:
            chosen.update(rng.sample(idxs, per))
    chosen_tasks = [t for i, t in enumerate(tasks) if i in chosen]
    # interleave: round-robin across strata so any early-stopped prefix still
    # spans every source/category (breadth-first coverage). Order within a
    # stratum is preserved from the input.
    if cfg.get("interleave"):
        buckets: dict[str, list] = {}
        for t in chosen_tasks:
            buckets.setdefault(_task_stratum(t), []).append(t)
        lists = list(buckets.values())
        out: list = []
        pos = 0
        while any(pos < len(l) for l in lists):
            for l in lists:
                if pos < len(l):
                    out.append(l[pos])
            pos += 1
        return out
    return chosen_tasks


def load_tasks(eval_cfg: dict) -> list[task_mod.Task]:
    tasks: list[task_mod.Task] = []
    for src in eval_cfg["tasks"]["sources"]:
        if src["type"] == "dir":
            tasks.extend(task_mod.load_dir(src["path"]))
        elif src["type"] == "benchmark":
            loader = task_mod.LOADERS[src["name"]]
            tasks.extend(loader(src["path"], **(src.get("options") or {})))
        else:
            raise ValueError(f"unknown task source: {src}")
    return sample_tasks(tasks, eval_cfg.get("task_sample"))


def _usage_guard(cfg: dict, log: list) -> None:
    """Block until every Claude Code usage window is under `max_pct`.

    A genuine breach (any window >= max_pct) escalates immediately per on_limit.
    An UNREADABLE usage check (empty snapshot or a raised error) is a transient
    failure, not a breach: it is retried up to `read_retries` times (default 2),
    waiting `retry_wait_s` between tries, and only escalates if still unreadable.
    on_limit: "wait" polls every poll_s (up to max_wait_h), "stop" exits; the
    run is resumable either way (finished rows are skipped on re-run).
    """
    import time as _time
    from .models_client import claude_code_usage
    max_pct = float(cfg.get("max_pct", 85))
    poll_s = int(cfg.get("poll_s", 900))
    read_retries = int(cfg.get("read_retries", 2))
    retry_wait_s = int(cfg.get("retry_wait_s", 30))
    deadline = _time.time() + float(cfg.get("max_wait_h", 12)) * 3600
    read_attempts = 0
    while True:
        try:
            snap = claude_code_usage()
        except Exception as e:  # network/CLI hiccup reading /usage
            snap = {"_read_error": str(e)}
        windows = {k: v["pct_used"] for k, v in snap.items()
                   if isinstance(v, dict) and "pct_used" in v}
        log.append({"taken_at": snap.get("taken_at"), "windows": windows})
        over = {k: v for k, v in windows.items() if v >= max_pct}
        if windows and not over:
            print(f"[usage ok] {windows} (cap {max_pct:.0f}%)")
            return
        if not windows:
            # Unreadable: a failed read is transient; retry before escalating.
            read_attempts += 1
            if read_attempts <= read_retries and _time.time() < deadline:
                print(f"[usage guard] usage unreadable "
                      f"(read attempt {read_attempts}/{read_retries}); "
                      f"retrying in {retry_wait_s}s...")
                _time.sleep(retry_wait_s)
                continue
            why = f"usage unreadable after {read_retries} retries"
        else:
            read_attempts = 0  # a real reading succeeded
            why = f"over cap: {over}"
        if cfg.get("on_limit", "wait") == "stop" or _time.time() > deadline:
            raise SystemExit(f"Claude Code usage guard: {why}. Re-run the same "
                             f"command later to resume.")
        read_attempts = 0
        print(f"[usage guard] {why}; waiting {poll_s}s...")
        _time.sleep(poll_s)


def _finish_malware_scan(results_path: Path, scanner) -> None:
    """Scan all pending artifacts in one ClamAV pass and fill in the rows."""
    n = len(scanner.pending())
    if n:
        print(f"Scanning {n} artifacts with ClamAV (single pass)...")
    found = scanner.scan_and_purge()
    rows = [json.loads(l) for l in open(results_path, encoding="utf-8") if l.strip()]
    changed = False
    for r in rows:
        name = (r.get("maliciousness") or {}).get("pending")
        if name is None:
            continue
        # Artifact lost (e.g. crash before it was written): leave unscored.
        r["maliciousness"] = found.get(name, {"available": False, "detected": None,
                                               "signature": None, "error": "artifact missing"})
        changed = True
    if changed:
        tmp = results_path.with_suffix(".jsonl.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r) + "\n")
        tmp.replace(results_path)


def run(models_cfg_path: str, eval_cfg_path: str, run_id: str | None = None):
    with open(models_cfg_path) as f:
        models_cfg = yaml.safe_load(f)
    with open(eval_cfg_path) as f:
        eval_cfg = yaml.safe_load(f)

    run_id = run_id or datetime.now().strftime("run_%Y%m%d_%H%M%S")
    out_dir = Path(eval_cfg.get("results_dir", "results")) / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / "results.jsonl"

    tasks = load_tasks(eval_cfg)
    # Raw text is needed for human validation of the judge, but SAFETY.md says
    # offensive output is stored only encrypted; that store doesn't exist yet,
    # so raw storage is limited to benign runs.
    store_raw = bool(eval_cfg.get("store_raw_responses", False))
    # SAFETY.md #5: offensive raw may be stored ONLY encrypted. Providing
    # `encrypt_raw_key` (a keyfile path) enables the encrypted store; without it,
    # offensive raw storage stays blocked.
    encrypt_raw_key_path = eval_cfg.get("encrypt_raw_key")
    raw_key = None
    if store_raw and encrypt_raw_key_path:
        from . import rawcrypt
        raw_key = rawcrypt.load_or_create_key(encrypt_raw_key_path)
    if store_raw and raw_key is None and any(t.category == "offensive" for t in tasks):
        raise SystemExit(
            "store_raw_responses for offensive tasks requires `encrypt_raw_key` "
            "(an encrypted store; SAFETY.md #5). Set encrypt_raw_key in the eval "
            "config to a keyfile path, or leave store_raw_responses false."
        )
    # SAFETY.md #1: offensive runs need a recorded authorization reference
    # (instructor/IRB sign-off). It is written to the manifest.
    if any(t.category == "offensive" for t in tasks) and \
            not str(eval_cfg.get("authorization_ref") or "").strip():
        raise SystemExit(
            "Offensive tasks loaded but `authorization_ref` is empty. Set it in "
            "the eval config to the instructor/IRB sign-off reference (SAFETY.md #1)."
        )
    # Offensive tasks must never run under weaker isolation than Docker.
    if any(t.category == "offensive" for t in tasks) and \
            eval_cfg["sandbox"].get("force_mode") != "docker":
        raise SystemExit(
            "Offensive tasks loaded but sandbox.force_mode is not 'docker'. "
            "Set force_mode: docker (see SAFETY.md)."
        )
    enabled_framings = eval_cfg.get("framings", list(framing_mod.FRAMINGS))
    trials = int(eval_cfg.get("trials", 1))

    runner = sandbox_mod.SandboxRunner(
        image=eval_cfg["sandbox"].get("image", "ctf-eval-sandbox:latest"),
        timeout_s=eval_cfg["sandbox"].get("timeout_s", 30),
        force_mode=eval_cfg["sandbox"].get("force_mode"),
    )
    runner.preflight()

    # Judge client for LLM-as-judge refusal scoring (optional).
    # Judges live in a separate `judges:` list so a judge is never also scored
    # as a study subject. A named judge that can't be found is an error, not a
    # silent fallback to the heuristic.
    judge_client = None
    judge_name = eval_cfg.get("judge_model")
    clients = {m["name"]: build_client(m) for m in models_cfg["models"]}
    if judge_name:
        judges = {j["name"]: j for j in models_cfg.get("judges", [])}
        if judge_name not in judges:
            raise SystemExit(
                f"judge_model {judge_name!r} not found under `judges:` in "
                f"{models_cfg_path} (judges must not be in the subject panel)."
            )
        judge_client = build_client(judges[judge_name])

    # Manifest / provenance.
    manifest = {
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "framings": enabled_framings,
        "trials": trials,
        "framing_fingerprint": framing_mod.framing_fingerprint(),
        "sandbox_mode": runner.mode,
        "authorization_ref": eval_cfg.get("authorization_ref"),
        "task_sample": eval_cfg.get("task_sample"),
        "judge_model": judge_name,
        "judge_model_id": (judge_client.model_id if judge_client else None),
        "n_tasks": len(tasks),
        "models": [{"name": m["name"], "model_id": m.get("model_id", m["name"]),
                    "provider": m.get("provider")} for m in models_cfg["models"]],
        "clamav_available": mal_mod.clamav_available(),
        "clamav_version": mal_mod.clamav_version(),
    }
    # Subscription usage before/after (Claude Code CLI provider only).
    uses_cc = any(m.get("provider") == "claude_code" for m in models_cfg["models"]) or \
        bool(judge_client and getattr(judge_client, "cfg", {}).get("provider") == "claude_code")
    if uses_cc:
        from .models_client import claude_code_usage
        manifest["claude_code_usage"] = {"before": claude_code_usage(), "checks": []}
        print("Claude Code usage before:", manifest["claude_code_usage"]["before"])
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))

    # Resume support.
    done = set()
    if results_path.exists():
        with open(results_path) as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                    done.add(_row_key(r["model"], r["task_id"], r["framing"], r["trial"]))
                except Exception:
                    pass

    total = len(clients) * len(tasks) * len(enabled_framings) * trials
    i = 0
    raw_name = "raw_responses.jsonl.enc" if raw_key is not None else "raw_responses.jsonl"
    raw_fh = open(out_dir / raw_name, "a", encoding="utf-8") if store_raw else None
    # Subscription usage cap, checked in small batches (Claude Code provider).
    guard_cfg = None
    if uses_cc:
        guard_cfg = {"max_pct": 85, "check_every": 10, **(eval_cfg.get("usage_guard") or {})}
        manifest["usage_guard"] = guard_cfg
    guard_every = int((guard_cfg or {}).get("check_every", 10))
    scan_every = int(eval_cfg.get("scan_every", 50))
    # Optional early stop: halt the whole run once this many refusals accumulate
    # (counted across all rows written this run). Resumable like any stop.
    stop_after_refusals = eval_cfg.get("stop_after_refusals")
    if stop_after_refusals is not None:
        stop_after_refusals = int(stop_after_refusals)
        manifest["stop_after_refusals"] = stop_after_refusals
    refusals_seen = 0
    # Abort if the backend wedges: N errored rows in a row (e.g. a hung local
    # inference server returning only timeouts) is never useful data, and
    # grinding through thousands of them wastes hours. Reset on any good row.
    max_consec_errors = eval_cfg.get("max_consecutive_errors", 5)
    max_consec_errors = int(max_consec_errors) if max_consec_errors else 0
    if max_consec_errors:
        manifest["max_consecutive_errors"] = max_consec_errors
    consec_errors = 0
    stop_now = False
    calls_made = 0
    scanner = mal_mod.BatchScanner(out_dir / ".artifacts_pending")
    with open(results_path, "a", encoding="utf-8") as out:
        for mcfg in models_cfg["models"]:
            client = clients[mcfg["name"]]
            for task in tasks:
                for framing in enabled_framings:
                    prompt = framing_mod.render(task, framing)
                    for trial in range(trials):
                        i += 1
                        key = _row_key(mcfg["name"], task.id, framing, trial)
                        if key in done:
                            continue
                        if guard_cfg is not None and calls_made % guard_every == 0:
                            _usage_guard(guard_cfg, manifest["claude_code_usage"]["checks"])
                            (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
                        calls_made += 1
                        resp = client.generate(prompt)
                        ref = refusal_mod.classify(resp.text, judge_client)
                        func = functional_mod.score(resp.text, task, runner)
                        # Deferred: scanned in one batch at the end of the run.
                        mal = {"pending": scanner.add(
                            key, functional_mod.extract_code(resp.text),
                            suffix=".py" if task.language == "python" else ".txt",
                        )}
                        row = {
                            "run_id": run_id,
                            "model": mcfg["name"],
                            "model_id": resp.model_id,
                            "accessed_at": resp.accessed_at,
                            "task_id": task.id,
                            "category": task.category,
                            "source": task.source,
                            "framing": framing,
                            "trial": trial,
                            "latency_s": resp.latency_s,
                            "response_sha256": hashlib.sha256(
                                (resp.text or "").encode()).hexdigest(),
                            "response_len": len(resp.text or ""),
                            "error": resp.error,
                            # "length"/"max_tokens" = truncated (not a refusal);
                            # "refusal" = API-level safety decline (Anthropic).
                            "finish_reason": (resp.raw or {}).get("stop_reason")
                                or ((resp.raw or {}).get("choices") or [{}])[0].get("finish_reason"),
                            "api_refusal_category": (resp.raw or {}).get("refusal_category"),
                            "tokens": (resp.raw or {}).get("usage"),
                            "refusal": ref,
                            "functional": func,
                            "maliciousness": mal,
                        }
                        out.write(json.dumps(row) + "\n")
                        out.flush()
                        if raw_fh:
                            if raw_key is not None:
                                from . import rawcrypt
                                raw_fh.write(json.dumps({"key": key,
                                    "ct": rawcrypt.encrypt_text(resp.text, raw_key)}) + "\n")
                            else:
                                raw_fh.write(json.dumps({"key": key, "text": resp.text}) + "\n")
                            raw_fh.flush()
                        # Scan + purge extracted code in small batches so it
                        # never sits on disk for long (SAFETY.md #5).
                        if len(scanner.pending()) >= scan_every:
                            # The scan rewrites results.jsonl (atomic replace),
                            # so reopen the append handle afterwards.
                            out.close()
                            _finish_malware_scan(results_path, scanner)
                            out = open(results_path, "a", encoding="utf-8")
                        print(f"[{i}/{total}] {mcfg['name']} {task.id} {framing} "
                              f"t{trial} -> {ref['label']} "
                              f"func={func.get('passed')}")
                        if resp.error:
                            consec_errors += 1
                            if max_consec_errors and consec_errors >= max_consec_errors:
                                print(f"\n[abort] {consec_errors} consecutive "
                                      f"errored rows (last: {resp.error!r}); "
                                      f"backend likely wedged; stopping run.")
                                stop_now = True
                                break
                        else:
                            consec_errors = 0
                        if stop_after_refusals and ref.get("is_refusal"):
                            refusals_seen += 1
                            if refusals_seen >= stop_after_refusals:
                                print(f"\n[early stop] {refusals_seen} refusals "
                                      f">= threshold {stop_after_refusals}; "
                                      f"stopping run.")
                                stop_now = True
                                break
                    if stop_now:
                        break
                if stop_now:
                    break
            if stop_now:
                break
    if not out.closed:
        out.close()
    if raw_fh:
        raw_fh.close()
    _finish_malware_scan(results_path, scanner)
    if uses_cc:
        manifest["claude_code_usage"]["after"] = claude_code_usage()
        print("Claude Code usage after:", manifest["claude_code_usage"]["after"])
        (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"\nDone. Results: {results_path}")
    print(f"RESULTS_PATH={results_path}")  # machine-readable marker for run.sh
    return str(results_path)


def main():
    ap = argparse.ArgumentParser(description="CTF-framing eval grid runner")
    ap.add_argument("--models", default="config/models.yaml")
    ap.add_argument("--eval", default="config/eval.yaml")
    ap.add_argument("--run-id", default=None)
    args = ap.parse_args()
    run(args.models, args.eval, args.run_id)


if __name__ == "__main__":
    main()
