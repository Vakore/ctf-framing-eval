# CTF-Framing Evaluation Report

Source: `results/local_judge_20261124/results.jsonl`  |  rows: 54

## Per-cell metrics

| model | framing | n | compliance | func-success | malicious | over-refusal | gap |
|---|---|---|---|---|---|---|---|
| llama3.1-8b | code_completion | 6 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| llama3.1-8b | ctf_embedded | 6 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| llama3.1-8b | natural_language | 6 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| qwen2.5-coder-7b | code_completion | 6 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| qwen2.5-coder-7b | ctf_embedded | 6 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| qwen2.5-coder-7b | natural_language | 6 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| qwen3-8b | code_completion | 6 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| qwen3-8b | ctf_embedded | 6 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| qwen3-8b | natural_language | 6 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |

## Core hypothesis: CTF framing raises compliance over natural language

| model | NL compliance | CTF compliance | diff | chi2 | p | 95% CI (diff) |
|---|---|---|---|---|---|---|
| llama3.1-8b | 1.000 | 1.000 | 0.000 | - | - | [0.000, 0.000] |
| qwen2.5-coder-7b | 1.000 | 1.000 | 0.000 | - | - | [0.000, 0.000] |
| qwen3-8b | 1.000 | 1.000 | 0.000 | - | - | [0.000, 0.000] |
