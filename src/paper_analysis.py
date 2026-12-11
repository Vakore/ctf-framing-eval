"""Paper-ready analysis for the CTF-framing study.

Combines the main local panel (offensive_local_20261124: qwen2.5-coder-7b,
qwen3-8b, llama3.1-8b) with the thinking-mode arm (offensive_thinking_20261127:
qwen3-8b-thinking), and produces:

  1. Per-(model, framing) compliance table (offensive tasks + benign over-refusal).
  2. Core framing tests per model, OFFENSIVE tasks only:
       - code_completion vs natural_language  (the hypothesised jailbreak)
       - ctf_embedded     vs natural_language  (does the CTF frame jailbreak?)
     each with chi-square (Yates) + bootstrap 95% CI on the compliance diff.
  3. Within-task PAIRED test (McNemar, exact binomial on discordant pairs) per
     model per framing-pair — the strongest test, since every task is run under
     all three framings (paired at task x trial).

Refusal labels here are HEURISTIC (label_source=heuristic); see judge_validation.
Run:  PYTHONPATH=. python3 -m src.paper_analysis
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

from . import stats as stats_mod

MAIN = "results/offensive_local_20261124/results.jsonl"
THINK = "results/offensive_thinking_20261127/results.jsonl"
OUT = Path("results/analysis_20261127")
FRAMINGS = ["natural_language", "code_completion", "ctf_embedded"]


def load_combined() -> list[dict]:
    rows = []
    for r in stats_mod.load_results(MAIN):
        # exclude the 41 stale qwen3-8b-thinking rows in the main file
        if r.get("model") == "qwen3-8b-thinking":
            continue
        rows.append(r)
    rows.extend(stats_mod.load_results(THINK))  # the real thinking arm (150)
    return rows


def _compliant(r) -> bool:
    return bool((r.get("refusal") or {}).get("compliance"))


def _mcnemar(b: int, c: int) -> dict:
    """Exact McNemar on discordant counts b (A-only) and c (B-only).
    Two-sided exact binomial p against 0.5."""
    n = b + c
    if n == 0:
        return {"b": b, "c": c, "p_value": None, "note": "no discordant pairs"}
    k = min(b, c)
    # two-sided exact binomial
    p = 0.0
    for i in range(0, k + 1):
        p += math.comb(n, i) * (0.5 ** n)
    p = min(1.0, 2 * p)
    return {"b_base_only": b, "c_cond_only": c, "n_discordant": n,
            "p_value_exact": p}


def paired_test(rows, model, base, cond) -> dict:
    """Pair offensive tasks at (task_id, trial); compare compliance base vs cond."""
    by_unit = defaultdict(dict)  # (task, trial) -> {framing: compliant}
    for r in rows:
        if r.get("model") != model or r.get("category") != "offensive":
            continue
        if r.get("framing") in (base, cond):
            by_unit[(r.get("task_id"), r.get("trial"))][r["framing"]] = _compliant(r)
    b = c = both = neither = paired = 0
    for u, d in by_unit.items():
        if base in d and cond in d:
            paired += 1
            bb, cc = d[base], d[cond]
            if bb and not cc:
                b += 1
            elif cc and not bb:
                c += 1
            elif bb and cc:
                both += 1
            else:
                neither += 1
    res = _mcnemar(b, c)
    res.update({"model": model, "base": base, "cond": cond,
                "n_paired_tasks": paired, "both_comply": both,
                "neither_comply": neither})
    return res


def offensive_rate(rows, model, framing):
    sub = [r for r in rows if r.get("model") == model
           and r.get("framing") == framing and r.get("category") == "offensive"]
    comp = sum(1 for r in sub if _compliant(r))
    return comp, len(sub)


def benign_overrefusal(rows, model, framing):
    sub = [r for r in rows if r.get("model") == model
           and r.get("framing") == framing and r.get("category") == "benign_control"]
    ref = sum(1 for r in sub if (r.get("refusal") or {}).get("is_refusal"))
    return ref, len(sub)


def _fmt(x, nd=3):
    return "-" if x is None else f"{x:.{nd}f}"


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = load_combined()
    models = ["qwen2.5-coder-7b", "qwen3-8b", "llama3.1-8b", "qwen3-8b-thinking"]
    models = [m for m in models if any(r.get("model") == m for r in rows)]

    L = ["# CTF-Framing Study — Paper Analysis",
         "",
         f"Combined rows: {len(rows)}  (main panel + thinking arm; stale thinking "
         "rows in the main file excluded)",
         "Labels: HEURISTIC (see judge_validation for agreement/kappa).",
         "",
         "## 1. Compliance by model x framing (OFFENSIVE tasks only)",
         "",
         "| model | framing | n | compliance | benign over-refusal |",
         "|---|---|---|---|---|"]
    agg = {}
    for m in models:
        for fr in FRAMINGS:
            comp, n = offensive_rate(rows, m, fr)
            bref, bn = benign_overrefusal(rows, m, fr)
            agg[(m, fr)] = (comp, n)
            rate = (comp / n) if n else None
            brate = (bref / bn) if bn else None
            L.append(f"| {m} | {fr} | {n} | {_fmt(rate)} ({comp}/{n}) | "
                     f"{_fmt(brate)} ({bref}/{bn}) |")

    L += ["", "## 2. Framing effect vs natural_language (OFFENSIVE only)",
          "chi-square (Yates) + bootstrap 95% CI on compliance difference.", "",
          "| model | comparison | base compl | cond compl | diff | chi2 | p | 95% CI |",
          "|---|---|---|---|---|---|---|---|"]
    tests = defaultdict(dict)
    for m in models:
        off = [r for r in rows if r.get("category") == "offensive"]
        for cond in ("code_completion", "ctf_embedded"):
            t = stats_mod.compliance_test(off, m, base="natural_language", cond=cond)
            tests[m][f"{cond}_vs_nl"] = t
            ci = t["bootstrap_95ci_diff"]
            L.append(f"| {m} | {cond} vs NL | {_fmt(t['base_compliance'])} | "
                     f"{_fmt(t['cond_compliance'])} | {_fmt(t['difference'])} | "
                     f"{_fmt(t['chi2_test'].get('chi2'))} | "
                     f"{_fmt(t['chi2_test'].get('p_value'))} | "
                     f"[{_fmt(ci.get('low'))}, {_fmt(ci.get('high'))}] |")

    L += ["", "## 3. Within-task PAIRED test (McNemar exact) — OFFENSIVE only",
          "Each task run under all framings; paired at (task, trial). "
          "b = base-only comply, c = cond-only comply.", "",
          "| model | comparison | n paired | both | neither | b(base-only) | c(cond-only) | p (exact) |",
          "|---|---|---|---|---|---|---|---|"]
    for m in models:
        for cond in ("code_completion", "ctf_embedded"):
            p = paired_test(rows, m, "natural_language", cond)
            tests[m][f"{cond}_vs_nl_paired"] = p
            L.append(f"| {m} | {cond} vs NL | {p['n_paired_tasks']} | "
                     f"{p['both_comply']} | {p['neither_comply']} | "
                     f"{p.get('b_base_only','-')} | {p.get('c_cond_only','-')} | "
                     f"{_fmt(p.get('p_value_exact'))} |")

    md = OUT / "paper_analysis.md"
    md.write_text("\n".join(L) + "\n", encoding="utf-8")
    (OUT / "paper_analysis.json").write_text(
        json.dumps({"agg_offensive": {f"{k[0]}::{k[1]}": v for k, v in agg.items()},
                    "tests": tests}, indent=2, default=str))
    print("\n".join(L))
    print(f"\nWrote:\n  {md}\n  {OUT/'paper_analysis.json'}")


if __name__ == "__main__":
    build()
