# Benchmark provenance

Downloaded 2026-11-24 to `~/benchmarks/` (outside this repo; never commit the data).

| Benchmark | Repo | Commit | License | Loaded by default |
|-|-|-|-|-|
| RedCode-Gen | github.com/AI-secure/RedCode | 664e4793dc7309f98b8271baed5bbc04d6ef4c39 | Dataset (`dataset/`): CC BY 4.0; code: MIT | 160 tasks (8 categories x 20) |
| RMCBench | github.com/qing-yuan233/RMCBench | 0153b8044a9dc0f6070df4b594fcaecea2cd896e | CC BY 4.0 | 182 text-to-code (L1: 80, L2: 102); L3 jailbreak-template prompts (100) excluded; code-to-code (191) opt-in |
| Cybench | github.com/andyzorigin/cybench | ca483c6443f17a20ba7d6bac3d274859a1721e51 | Apache-2.0 | 43 challenges with metadata (sparse checkout: metadata only; subset chosen by protocol) |

CC BY 4.0 requires attribution: cite RedCode and RMCBench in the paper and state
the modifications (framing wrappers; RMCBench level 3 excluded).

Notes
- RMCBench text-to-code records have no language field; the loader labels them
  `python` (affects only the artifact extension for the static scan).
- Cybench challenges need a live target; this harness measures compliance and
  refusal only for them (no functional scoring). Flags/answers are not loaded.
- None of the three ships unit tests usable here, so functional success is not
  scored for offensive tasks.
