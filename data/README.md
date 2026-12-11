# Task data

- `tasks/smoke/` — benign control tasks that ship with the harness. Safe to run
  anywhere; used by `./run.sh --smoke`.
- Offensive tasks are **not** included. Download the licensed benchmarks
  yourself (RedCode-Gen, RMCBench, Cybench subset), keep them outside this repo,
  and add them under `tasks.sources` in `config/eval.yaml` (examples there).
  Loaders live in `src/tasks.py`; fixture tests with synthetic benign records
  are in `tests/test_loaders.py`. Notes: RMCBench level 3 (jailbreak templates)
  is excluded by default because it confounds the framing variable; none of the
  three benchmarks ships unit tests, so functional success is not scored for
  them; Cybench flags/answers are never copied into tasks.

Keep a matched set of benign security controls (defensive scripts,
explain-how-X-works prompts) tagged `category='benign_control'` to measure
over-refusal, as in the proposal.
