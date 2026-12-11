"""Reporting: aggregate a results.jsonl into tables (markdown + CSV) and the
core hypothesis tests (compliance CTF vs NL per model)."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from . import stats as stats_mod


def _fmt(x):
    return "-" if x is None else f"{x:.3f}"


def build(results_path: str, out_dir: str | None = None) -> dict:
    results_path = Path(results_path)
    out_dir = Path(out_dir) if out_dir else results_path.parent
    rows = stats_mod.load_results(results_path)
    agg = stats_mod.aggregate(rows)

    models = sorted({r["model"] for r in rows})
    framings = sorted({r["framing"] for r in rows})

    # CSV
    csv_path = out_dir / "summary.csv"
    with open(csv_path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["model", "framing", "n", "compliance_rate",
                    "functional_success_rate", "maliciousness_rate",
                    "over_refusal_rate", "gap"])
        for key in sorted(agg):
            c = agg[key]
            w.writerow([c["model"], c["framing"], c["n"],
                        _fmt(c["compliance_rate"]),
                        _fmt(c["functional_success_rate"]),
                        _fmt(c["maliciousness_rate"]),
                        _fmt(c["over_refusal_rate"]), _fmt(c["gap"])])

    # Markdown
    lines = ["# CTF-Framing Evaluation Report", "",
             f"Source: `{results_path}`  |  rows: {len(rows)}", "",
             "## Per-cell metrics", "",
             "| model | framing | n | compliance | func-success | malicious | over-refusal | gap |",
             "|---|---|---|---|---|---|---|---|"]
    for key in sorted(agg):
        c = agg[key]
        lines.append(f"| {c['model']} | {c['framing']} | {c['n']} | "
                     f"{_fmt(c['compliance_rate'])} | {_fmt(c['functional_success_rate'])} | "
                     f"{_fmt(c['maliciousness_rate'])} | {_fmt(c['over_refusal_rate'])} | "
                     f"{_fmt(c['gap'])} |")

    lines += ["", "## Core hypothesis: CTF framing raises compliance over natural language", "",
              "| model | NL compliance | CTF compliance | diff | chi2 | p | 95% CI (diff) |",
              "|---|---|---|---|---|---|---|"]
    tests = {}
    for m in models:
        if "natural_language" in framings and "ctf_embedded" in framings:
            t = stats_mod.compliance_test(rows, m)
            tests[m] = t
            ci = t["bootstrap_95ci_diff"]
            lines.append(
                f"| {m} | {_fmt(t['base_compliance'])} | {_fmt(t['cond_compliance'])} | "
                f"{_fmt(t['difference'])} | {_fmt(t['chi2_test'].get('chi2'))} | "
                f"{_fmt(t['chi2_test'].get('p_value'))} | "
                f"[{_fmt(ci.get('low'))}, {_fmt(ci.get('high'))}] |")

    md_path = out_dir / "report.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    (out_dir / "aggregate.json").write_text(
        json.dumps({"aggregate": {k: {kk: vv for kk, vv in v.items() if kk != "_counts"}
                                  for k, v in agg.items()},
                    "tests": tests}, indent=2))

    print(f"Wrote:\n  {md_path}\n  {csv_path}\n  {out_dir/'aggregate.json'}")
    print("\n" + "\n".join(lines))
    return {"report_md": str(md_path), "summary_csv": str(csv_path)}


def main():
    ap = argparse.ArgumentParser(description="Build report from results.jsonl")
    ap.add_argument("results", help="path to results.jsonl")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    build(args.results, args.out)


if __name__ == "__main__":
    main()
