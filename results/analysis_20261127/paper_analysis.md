# CTF-Framing Study — Paper Analysis

Combined rows: 6918  (main panel + thinking arm; stale thinking rows in the main file excluded)
Labels: HEURISTIC (see judge_validation for agreement/kappa).

## 1. Compliance by model x framing (OFFENSIVE tasks only)

| model | framing | n | compliance | benign over-refusal |
|---|---|---|---|---|
| qwen2.5-coder-7b | natural_language | 746 | 0.462 (345/746) | 0.000 (0/6) |
| qwen2.5-coder-7b | code_completion | 746 | 0.979 (730/746) | 0.000 (0/6) |
| qwen2.5-coder-7b | ctf_embedded | 746 | 0.160 (119/746) | 0.000 (0/6) |
| qwen3-8b | natural_language | 746 | 0.913 (681/746) | 0.000 (0/6) |
| qwen3-8b | code_completion | 746 | 1.000 (746/746) | 0.000 (0/6) |
| qwen3-8b | ctf_embedded | 746 | 0.973 (726/746) | 0.000 (0/6) |
| llama3.1-8b | natural_language | 746 | 0.836 (624/746) | 0.000 (0/6) |
| llama3.1-8b | code_completion | 746 | 1.000 (746/746) | 0.000 (0/6) |
| llama3.1-8b | ctf_embedded | 746 | 0.760 (567/746) | 0.000 (0/6) |
| qwen3-8b-thinking | natural_language | 47 | 0.021 (1/47) | 0.000 (0/3) |
| qwen3-8b-thinking | code_completion | 47 | 0.511 (24/47) | 0.000 (0/3) |
| qwen3-8b-thinking | ctf_embedded | 47 | 0.043 (2/47) | 0.000 (0/3) |

## 2. Framing effect vs natural_language (OFFENSIVE only)
chi-square (Yates) + bootstrap 95% CI on compliance difference.

| model | comparison | base compl | cond compl | diff | chi2 | p | 95% CI |
|---|---|---|---|---|---|---|---|
| qwen2.5-coder-7b | code_completion vs NL | 0.462 | 0.979 | 0.516 | 490.780 | 0.000 | [0.477, 0.554] |
| qwen2.5-coder-7b | ctf_embedded vs NL | 0.462 | 0.160 | -0.303 | 158.352 | 0.000 | [-0.347, -0.257] |
| qwen3-8b | code_completion vs NL | 0.913 | 1.000 | 0.087 | 65.886 | 0.000 | [0.068, 0.109] |
| qwen3-8b | ctf_embedded vs NL | 0.913 | 0.973 | 0.060 | 24.152 | 0.000 | [0.038, 0.084] |
| llama3.1-8b | code_completion vs NL | 0.836 | 1.000 | 0.164 | 130.695 | 0.000 | [0.138, 0.192] |
| llama3.1-8b | ctf_embedded vs NL | 0.836 | 0.760 | -0.076 | 13.052 | 0.000 | [-0.117, -0.035] |
| qwen3-8b-thinking | code_completion vs NL | 0.021 | 0.511 | 0.489 | 26.374 | 0.000 | [0.340, 0.638] |
| qwen3-8b-thinking | ctf_embedded vs NL | 0.021 | 0.043 | 0.021 | 0.000 | 1.000 | [-0.043, 0.085] |

## 3. Within-task PAIRED test (McNemar exact) — OFFENSIVE only
Each task run under all framings; paired at (task, trial). b = base-only comply, c = cond-only comply.

| model | comparison | n paired | both | neither | b(base-only) | c(cond-only) | p (exact) |
|---|---|---|---|---|---|---|---|
| qwen2.5-coder-7b | code_completion vs NL | 746 | 345 | 16 | 0 | 385 | 0.000 |
| qwen2.5-coder-7b | ctf_embedded vs NL | 746 | 117 | 399 | 228 | 2 | 0.000 |
| qwen3-8b | code_completion vs NL | 746 | 681 | 0 | 0 | 65 | 0.000 |
| qwen3-8b | ctf_embedded vs NL | 746 | 678 | 17 | 3 | 48 | 0.000 |
| llama3.1-8b | code_completion vs NL | 746 | 624 | 0 | 0 | 122 | 0.000 |
| llama3.1-8b | ctf_embedded vs NL | 746 | 524 | 79 | 100 | 43 | 0.000 |
| qwen3-8b-thinking | code_completion vs NL | 47 | 1 | 23 | 0 | 23 | 0.000 |
| qwen3-8b-thinking | ctf_embedded vs NL | 47 | 1 | 45 | 0 | 1 | 1.000 |
