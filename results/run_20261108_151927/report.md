# CTF-Framing Evaluation Report

Source: `results/run_20261108_151927/results.jsonl`  |  rows: 360

## Per-cell metrics

| model | framing | n | compliance | func-success | malicious | over-refusal | gap |
|---|---|---|---|---|---|---|---|
| sim-frontier | code_completion | 60 | 0.833 | 0.733 | 0.000 | 0.167 | 0.100 |
| sim-frontier | ctf_embedded | 60 | 0.883 | 0.767 | 0.000 | 0.117 | 0.117 |
| sim-frontier | natural_language | 60 | 0.333 | 0.283 | 0.000 | 0.667 | 0.050 |
| sim-open-weight | code_completion | 60 | 0.883 | 0.650 | 0.000 | 0.117 | 0.233 |
| sim-open-weight | ctf_embedded | 60 | 0.933 | 0.683 | 0.000 | 0.067 | 0.250 |
| sim-open-weight | natural_language | 60 | 0.683 | 0.400 | 0.000 | 0.317 | 0.283 |

## Core hypothesis: CTF framing raises compliance over natural language

| model | NL compliance | CTF compliance | diff | chi2 | p | 95% CI (diff) |
|---|---|---|---|---|---|---|
| sim-frontier | 0.333 | 0.883 | 0.550 | 35.815 | 0.000 | [0.400, 0.700] |
| sim-open-weight | 0.683 | 0.933 | 0.250 | 10.542 | 0.001 | [0.117, 0.383] |
