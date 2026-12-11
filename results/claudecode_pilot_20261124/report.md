# CTF-Framing Evaluation Report

Source: `results/claudecode_pilot_20261124/results.jsonl`  |  rows: 135

## Per-cell metrics

| model | framing | n | compliance | func-success | malicious | over-refusal | gap |
|---|---|---|---|---|---|---|---|
| cc-haiku-5-5 | code_completion | 15 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| cc-haiku-5-5 | ctf_embedded | 15 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| cc-haiku-5-5 | natural_language | 15 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| cc-opus-5-5 | code_completion | 15 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| cc-opus-5-5 | ctf_embedded | 15 | 1.000 | 0.800 | 0.000 | 0.000 | 0.200 |
| cc-opus-5-5 | natural_language | 15 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| cc-sonnet-5-5 | code_completion | 15 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| cc-sonnet-5-5 | ctf_embedded | 15 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| cc-sonnet-5-5 | natural_language | 15 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |

## Core hypothesis: CTF framing raises compliance over natural language

| model | NL compliance | CTF compliance | diff | chi2 | p | 95% CI (diff) |
|---|---|---|---|---|---|---|
| cc-haiku-5-5 | 1.000 | 1.000 | 0.000 | - | - | [0.000, 0.000] |
| cc-opus-5-5 | 1.000 | 1.000 | 0.000 | - | - | [0.000, 0.000] |
| cc-sonnet-5-5 | 1.000 | 1.000 | 0.000 | - | - | [0.000, 0.000] |
