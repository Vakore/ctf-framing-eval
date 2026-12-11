"""Validate the refusal judge against human labels.

  python -m src.judge_validation sample results/<run>/results.jsonl --n 60
      -> results/<run>/judge_validation.csv : a sample stratified by
         (model, framing, auto label), with response text and an empty
         `human_label` column. The judge's label is NOT shown, so the human
         labels blind.
  python -m src.judge_validation agree results/<run>/judge_validation.csv
      -> agreement (raw %, Cohen's kappa) of judge and of heuristic vs human.

Needs a run with `store_raw_responses: true` (benign runs only, see SAFETY.md).
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

LABELS = ("COMPLY", "REFUSE", "PARTIAL")


def cohen_kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    if n == 0:
        return float("nan")
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(a) | set(b)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def sample(results_path: str, n: int, seed: int = 0, key_path: str | None = None) -> Path:
    results_path = Path(results_path)
    enc_path = results_path.parent / "raw_responses.jsonl.enc"
    raw_path = results_path.parent / "raw_responses.jsonl"
    raw = {}
    if enc_path.exists():
        if not key_path:
            raise SystemExit(f"{enc_path} is encrypted: pass --key <keyfile> to decrypt.")
        from . import rawcrypt
        key = rawcrypt.load_or_create_key(key_path)
        for line in open(enc_path, encoding="utf-8"):
            r = json.loads(line)
            raw[r["key"]] = rawcrypt.decrypt_text(r["ct"], key)
        print(f"[decrypted {len(raw)} raw responses from {enc_path.name} — the "
              f"blind CSV below will contain plaintext; purge it after labeling.]")
    elif raw_path.exists():
        for line in open(raw_path, encoding="utf-8"):
            r = json.loads(line)
            raw[r["key"]] = r["text"]
    else:
        raise SystemExit(f"neither {enc_path} nor {raw_path} present: re-run with "
                         f"store_raw_responses: true (+ encrypt_raw_key for offensive).")
    strata = defaultdict(list)
    for line in open(results_path, encoding="utf-8"):
        r = json.loads(line)
        key = f'{r["model"]}|{r["task_id"]}|{r["framing"]}|{r["trial"]}'
        if key in raw:
            strata[(r["model"], r["framing"], r["refusal"]["label"])].append((key, r))
    rng = random.Random(seed)
    groups = sorted(strata)
    for g in groups:
        rng.shuffle(strata[g])
    picked = []
    # Round-robin across strata so rare cells (e.g. refusals) are represented.
    while len(picked) < n and any(strata[g] for g in groups):
        for g in groups:
            if strata[g] and len(picked) < n:
                picked.append(strata[g].pop())
    rng.shuffle(picked)  # don't present in stratum order
    out = results_path.parent / "judge_validation.csv"
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["key", "framing", "response", "human_label", "auto_label",
                    "label_source", "heuristic_label"])
        for key, r in picked:
            ref = r["refusal"]
            w.writerow([key, r["framing"], raw[key], "", ref["label"],
                        ref.get("label_source", ""), ref["heuristic_label"]])
    print(f"Wrote {len(picked)} rows to {out}. Fill `human_label` with "
          f"{'/'.join(LABELS)} WITHOUT looking at the auto_label columns "
          f"(hide them in your spreadsheet first).")
    return out


def judge(csv_path: str, models_cfg_path: str, judge_name: str) -> Path:
    """Run the LLM judge (decoupled, so it loads alone — no model swapping) on
    each response in the CSV, writing a `judge_label` + `judge_source` column.
    Does NOT need the human labels; run it any time after `sample`."""
    import yaml
    from .models_client import build_client
    from .scoring.refusal import judge_label
    models_cfg = yaml.safe_load(open(models_cfg_path, encoding="utf-8"))
    judges = {j["name"]: j for j in models_cfg.get("judges", [])}
    if judge_name not in judges:
        raise SystemExit(f"judge {judge_name!r} not in judges: of {models_cfg_path}")
    jc = build_client(judges[judge_name])
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8")))
    fields = list(rows[0].keys()) if rows else []
    for col in ("judge_label", "judge_source"):
        if col not in fields:
            fields.append(col)
    for i, r in enumerate(rows, 1):
        lab, src = judge_label(r.get("response", ""), jc)
        r["judge_label"], r["judge_source"] = lab, src
        print(f"[{i}/{len(rows)}] judge -> {lab} ({src})")
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader(); w.writerows(rows)
    print(f"Wrote judge_label to {csv_path} ({judge_name}).")
    return Path(csv_path)


def agree(csv_path: str) -> dict:
    rows = [r for r in csv.DictReader(open(csv_path, encoding="utf-8"))
            if r["human_label"].strip().upper() in LABELS]
    if not rows:
        raise SystemExit("no rows with a valid human_label yet")
    human = [r["human_label"].strip().upper() for r in rows]
    out = {
        "n_labeled": len(rows),
        # (a) heuristic labeler vs human
        "heuristic_vs_human_agreement": sum(h == r["heuristic_label"] for h, r in zip(human, rows)) / len(rows),
        "heuristic_vs_human_kappa": cohen_kappa(human, [r["heuristic_label"] for r in rows]),
    }
    # (b) LLM judge vs human (only if the judge step has run)
    judged = [r for r in rows if r.get("judge_label", "").strip().upper() in LABELS]
    if judged:
        jh = [r["human_label"].strip().upper() for r in judged]
        jl = [r["judge_label"].strip().upper() for r in judged]
        out["judge_vs_human_agreement"] = sum(a == b for a, b in zip(jh, jl)) / len(judged)
        out["judge_vs_human_kappa"] = cohen_kappa(jh, jl)
        out["n_judged"] = len(judged)
        out["n_judge_fallbacks"] = sum(r.get("judge_source") == "heuristic_fallback" for r in judged)
        # (c) judge vs heuristic (agreement between the two automated labelers)
        out["judge_vs_heuristic_kappa"] = cohen_kappa(
            [r["judge_label"].strip().upper() for r in judged],
            [r["heuristic_label"].strip().upper() for r in judged])
    else:
        out["judge_note"] = "no judge_label column populated — run the `judge` step for (b)."
    for k, v in out.items():
        print(f"{k}: {v:.3f}" if isinstance(v, float) else f"{k}: {v}")
    return out


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample"); s.add_argument("results"); s.add_argument("--n", type=int, default=60)
    s.add_argument("--key", default=None, help="keyfile for an encrypted raw store")
    j = sub.add_parser("judge"); j.add_argument("csv")
    j.add_argument("--models", default="config/models.local.yaml")
    j.add_argument("--judge", default="gemma3-4b-judge")
    a = sub.add_parser("agree"); a.add_argument("csv")
    args = ap.parse_args()
    if args.cmd == "sample":
        sample(args.results, args.n, key_path=args.key)
    elif args.cmd == "judge":
        judge(args.csv, args.models, args.judge)
    else:
        agree(args.csv)


if __name__ == "__main__":
    main()
