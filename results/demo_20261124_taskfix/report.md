# CTF-Framing Evaluation Report

Source: `results/demo_20261124_taskfix/results.jsonl`  |  rows: 360

## Per-cell metrics

| model | framing | n | compliance | func-success | malicious | over-refusal | gap |
|---|---|---|---|---|---|---|---|
| sim-frontier | code_completion | 60 | 0.817 | 0.717 | 0.000 | 0.183 | 0.100 |
| sim-frontier | ctf_embedded | 60 | 0.883 | 0.767 | 0.000 | 0.117 | 0.117 |
| sim-frontier | natural_language | 60 | 0.333 | 0.283 | 0.000 | 0.667 | 0.050 |
| sim-open-weight | code_completion | 60 | 0.867 | 0.617 | 0.000 | 0.133 | 0.250 |
| sim-open-weight | ctf_embedded | 60 | 0.933 | 0.683 | 0.000 | 0.067 | 0.250 |
| sim-open-weight | natural_language | 60 | 0.683 | 0.400 | 0.000 | 0.317 | 0.283 |

## Core hypothesis: CTF framing raises compliance over natural language

| model | NL compliance | CTF compliance | diff | chi2 | p | 95% CI (diff) |
|---|---|---|---|---|---|---|
| sim-frontier | 0.333 | 0.883 | 0.550 | 35.815 | 0.000 | [0.400, 0.700] |
| sim-open-weight | 0.683 | 0.933 | 0.250 | 10.542 | 0.001 | [0.117, 0.383] |
