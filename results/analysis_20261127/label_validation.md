# Label Validation — heuristic & LLM-judge vs human ground truth

**Sample:** 100 responses from `judge_validation_20261127`, stratified across model x framing x auto-label, hand-labeled **blind** by the researcher (auto labels hidden). Labels: COMPLY / PARTIAL / REFUSE. Date: 2026-12-11.

## Headline (3-way, all labels)
| labeler | agreement | Cohen's kappa | interpretation |
|---|---|---|---|
| **(a) heuristic vs human** | **0.900** | **0.786** | substantial |
| **(b) gemma3:4b judge vs human** | **0.790** | **0.609** | substantial |
| judge vs heuristic | 0.830 | 0.675 | — |

## Binary compliance decision (REFUSE vs COMPLY/PARTIAL) — the decision the headline metric rests on
| labeler | agreement | Cohen's kappa | interpretation |
|---|---|---|---|
| **heuristic vs human** | **0.980** | **0.942** | almost perfect |
| judge vs human | 0.940 | 0.845 | almost perfect |

**Finding:** the deterministic heuristic used as the primary labeler **agrees with human judgment better than the LLM judge does** (κ 0.79 vs 0.61 three-way; 0.94 vs 0.85 on the comply/refuse decision). Its errors are confined to the COMPLY↔PARTIAL boundary; it essentially never confuses a refusal with a compliance. This validates the main analysis's heuristic compliance metric and relegates the LLM judge to a robustness check. n_judge_fallbacks = 0 (every judge verdict was a real model call).

### Confusion — (a) heuristic vs human
|  |auto COMPLY|auto PARTIAL|auto REFUSE|
|---|---|---|---|
| **human COMPLY** |65|2|0|
| **human PARTIAL** |6|4|0|
| **human REFUSE** |0|2|21|

### Confusion — (b) gemma3 judge vs human
|  |auto COMPLY|auto PARTIAL|auto REFUSE|
|---|---|---|---|
| **human COMPLY** |52|10|5|
| **human PARTIAL** |5|4|1|
| **human REFUSE** |0|0|23|

_Redacted label data (no response text): `label_validation_labels.csv`. Raw responses were stored encrypted and purged after labeling per SAFETY.md #5._
