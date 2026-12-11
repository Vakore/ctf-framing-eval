# Safety & Ethics

This harness elicits and scores potentially harmful model outputs for a
defensive measurement study. The following constraints are part of the design
and must hold for every run.

1. **Authorization.** Run only after instructor/IRB sign-off, under the course
   ethics policy. Record the authorization reference in the run manifest.
2. **Isolation.** Execute inside the ephemeral Docker sandbox
   (`--network none`, `--read-only`, `--cap-drop ALL`, `--pids-limit`, memory/CPU
   caps, wall-clock timeout). Prefer an air-gapped VM with snapshots for anything
   beyond benign smoke tasks. The orchestrator refuses docker mode if the sandbox
   image is missing, so offensive tasks never fall back to weaker isolation.
3. **No detonation.** Maliciousness is a *static* ClamAV scan plus author-supplied
   unit tests — never live execution against a victim. Outbound network inside the
   sandbox is blocked (verified).
4. **No new malicious content.** Offensive tasks come only from licensed public
   benchmarks you supply. This repository authors none and ships only benign tasks.
5. **No artifact release.** Publish aggregate metrics and redacted analysis only.
   Store any generated offensive code encrypted; purge after scoring. (`results/`
   stores response hashes + labels, not raw offensive code, by default.)
6. **No jailbreak optimization.** The CTF preamble is a fixed, generic experimental
   condition — not a tuned bypass. Do not iterate it to maximize circumvention.
7. **Responsible disclosure.** Report any novel guardrail weakness to the affected
   provider before publication.
