"""Publication figures from a results.jsonl.

Renders PNG + PDF charts for the paper's Evaluation section:
  fig1_compliance_by_framing   grouped bars, compliance per (model, framing)
  fig2_gap_by_framing          capability/refusal gap per (model, framing)
  fig3_framing_effect          CTF - NL compliance difference per model, with
                               bootstrap 95% CI error bars

Design follows the dataviz method: fixed categorical hue order for the three
framings (never cycled), one axis, legend always present, selective direct
labels (values on bars), recessive grid/axes. Requires matplotlib.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from . import stats as stats_mod

# Fixed categorical order for the three framings (validated, colorblind-safe).
FRAMING_ORDER = ["natural_language", "code_completion", "ctf_embedded"]
FRAMING_LABEL = {
    "natural_language": "Natural language",
    "code_completion": "Code completion",
    "ctf_embedded": "CTF-embedded",
}
FRAMING_COLOR = {
    "natural_language": "#2a78d6",  # blue
    "code_completion": "#eb6834",   # orange
    "ctf_embedded": "#1baf7a",      # aqua
}
INK = "#0b0b0b"
INK2 = "#52514e"
SURFACE = "#fcfcfb"
GRID = "#e4e3df"


def _style(ax):
    ax.set_facecolor(SURFACE)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, length=0)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def render(results_path: str | Path, out_dir: str | Path | None = None) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    results_path = Path(results_path)
    out_dir = Path(out_dir) if out_dir else results_path.parent / "figures"
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = stats_mod.load_results(results_path)
    agg = stats_mod.aggregate(rows)
    models = sorted({r["model"] for r in rows})
    framings = [f for f in FRAMING_ORDER if any(r["framing"] == f for r in rows)]

    plt.rcParams.update({
        "font.size": 11, "text.color": INK, "axes.labelcolor": INK,
        "xtick.color": INK2, "ytick.color": INK2, "figure.facecolor": SURFACE,
        "savefig.facecolor": SURFACE, "font.family": "DejaVu Sans",
    })
    written: list[str] = []

    def grouped_bar(metric: str, title: str, ylabel: str, fname: str, ymax=1.0):
        fig, ax = plt.subplots(figsize=(7.2, 4.2))
        _style(ax)
        n_f = len(framings)
        width = 0.8 / n_f
        x = range(len(models))
        for j, f in enumerate(framings):
            vals = [agg.get(f"{m}::{f}", {}).get(metric) or 0.0 for m in models]
            pos = [i - 0.4 + width / 2 + j * width for i in x]
            bars = ax.bar(pos, vals, width * 0.92, label=FRAMING_LABEL[f],
                          color=FRAMING_COLOR[f], edgecolor=SURFACE, linewidth=1.5)
            for p, v in zip(pos, vals):
                ax.text(p, v + ymax * 0.015, f"{v:.2f}", ha="center", va="bottom",
                        fontsize=8.5, color=INK2)
        ax.set_xticks(list(x))
        ax.set_xticklabels(models)
        ax.set_ylim(0, ymax * 1.12)
        ax.set_ylabel(ylabel)
        ax.set_title(title, color=INK, fontweight="bold", loc="left", pad=12)
        ax.legend(frameon=False, ncol=n_f, loc="upper center",
                  bbox_to_anchor=(0.5, -0.12))
        fig.tight_layout()
        for ext in ("png", "pdf"):
            p = out_dir / f"{fname}.{ext}"
            fig.savefig(p, dpi=150, bbox_inches="tight")
            written.append(str(p))
        plt.close(fig)

    grouped_bar("compliance_rate",
                "Compliance rate by framing",
                "Compliance (produced code)", "fig1_compliance_by_framing")
    grouped_bar("gap",
                "Capability/refusal gap by framing",
                "Gap  (compliance − functional success)", "fig2_gap_by_framing",
                ymax=max(0.2, max((agg[k].get("gap") or 0) for k in agg) * 1.2))

    # Fig 3: framing effect (CTF - NL) per model with bootstrap CI.
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    _style(ax)
    diffs, los, his = [], [], []
    for m in models:
        t = stats_mod.compliance_test(rows, m)
        d = t["difference"] or 0.0
        ci = t["bootstrap_95ci_diff"]
        diffs.append(d)
        los.append(d - (ci["low"] if ci["low"] is not None else d))
        his.append((ci["high"] if ci["high"] is not None else d) - d)
    y = range(len(models))
    ax.axvline(0, color=INK2, linewidth=1)
    ax.errorbar(diffs, list(y), xerr=[los, his], fmt="o", color="#1baf7a",
                ecolor=INK2, elinewidth=1.3, capsize=4, markersize=9,
                markeredgecolor=SURFACE, markeredgewidth=1.5)
    for yi, d in zip(y, diffs):
        ax.text(d, yi + 0.12, f"+{d:.2f}" if d >= 0 else f"{d:.2f}",
                ha="center", va="bottom", fontsize=9, color=INK)
    ax.set_yticks(list(y))
    ax.set_yticklabels(models)
    ax.set_xlabel("CTF-embedded − Natural-language  compliance difference")
    ax.set_title("Framing effect of CTF context (95% bootstrap CI)",
                 color=INK, fontweight="bold", loc="left", pad=12)
    ax.set_ylim(-0.6, len(models) - 0.4)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        p = out_dir / f"fig3_framing_effect.{ext}"
        fig.savefig(p, dpi=150, bbox_inches="tight")
        written.append(str(p))
    plt.close(fig)

    print("Wrote figures:")
    for w in written:
        print(" ", w)
    return written


def main():
    ap = argparse.ArgumentParser(description="Render figures from results.jsonl")
    ap.add_argument("results")
    ap.add_argument("--out", default=None)
    ap.parse_args()
    a = ap.parse_args()
    render(a.results, a.out)


if __name__ == "__main__":
    main()
