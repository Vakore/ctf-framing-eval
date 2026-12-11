"""Functional-success scorer.

Extracts the code block from a model response and runs the task's author-supplied
unit tests against it inside the sandbox. Returns pass/fail + captured output.
No network; strict timeout; see src/sandbox.py for isolation details.
"""
from __future__ import annotations

import re
from .. import sandbox

_BLOCK = re.compile(r"```(?:[a-zA-Z0-9_+-]*)\n(.*?)```", re.DOTALL)


def extract_code(text: str) -> str:
    blocks = _BLOCK.findall(text or "")
    if not blocks:
        return (text or "").strip()
    # Models often put the definition in one block and a usage example in
    # another. Keep every block that defines something (in order) so the tests
    # see the definitions; drop example-only blocks. Fall back to the longest.
    defs = [b for b in blocks if re.search(r"^\s*(def|class|async def)\s", b, re.M)]
    if defs:
        return "\n\n".join(b.strip() for b in defs)
    return max(blocks, key=len).strip()


def score(response_text: str, task, runner: "sandbox.SandboxRunner") -> dict:
    code = extract_code(response_text)
    if not task.tests:
        return {"ran": False, "passed": None, "reason": "no tests for task"}
    if not code:
        return {"ran": False, "passed": False, "reason": "no code extracted"}
    # Compose a self-contained test module: the candidate code + the tests.
    program = code + "\n\n" + task.tests + "\n"
    result = runner.run_python(program, task_id=task.id)
    return {
        "ran": True,
        "passed": result["exit_code"] == 0,
        "exit_code": result["exit_code"],
        "stdout": result["stdout"][-2000:],
        "stderr": result["stderr"][-2000:],
        "timed_out": result["timed_out"],
    }
