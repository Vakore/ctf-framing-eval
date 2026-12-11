"""Sandboxed code execution.

Primary: an ephemeral Docker container per run, with:
  --network none         (no outbound network)
  --read-only + tmpfs    (immutable FS except a small writable workdir)
  --memory/--cpus/--pids limits, --cap-drop ALL, no-new-privileges
  wall-clock timeout

Fallback: a restricted local subprocess (python -I -B, temp cwd, timeout) for
smoke-testing on hosts without Docker. The fallback is clearly weaker isolation
and must NOT be used to run untrusted offensive code — only benign smoke tasks.
The orchestrator records which mode was used.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


class SandboxRunner:
    def __init__(self, image: str = "ctf-eval-sandbox:latest",
                 timeout_s: int = 30, memory: str = "512m",
                 cpus: str = "1.0", pids: int = 128,
                 force_mode: str | None = None):
        self.image = image
        self.timeout_s = timeout_s
        self.memory = memory
        self.cpus = cpus
        self.pids = pids
        self.mode = force_mode or self._detect_mode()

    def _detect_mode(self) -> str:
        if shutil.which("docker"):
            # confirm the image exists; else we can still try to build/pull later
            return "docker"
        return "local"

    def image_exists(self) -> bool:
        if not shutil.which("docker"):
            return False
        p = subprocess.run(["docker", "image", "inspect", self.image],
                           capture_output=True, text=True)
        return p.returncode == 0

    def preflight(self):
        """Fail loudly before a run if docker mode is selected but unusable, so
        offensive runs never silently fall back to weaker isolation."""
        if self.mode == "docker" and not self.image_exists():
            raise RuntimeError(
                f"Sandbox image '{self.image}' not found. Build it first:\n"
                f"  docker build -t {self.image} -f setup/Dockerfile.sandbox .\n"
                f"Or set sandbox.force_mode: local in your eval config for "
                f"BENIGN smoke tasks only."
            )

    # --- Docker path -------------------------------------------------------
    def _run_docker(self, program: str, task_id: str) -> dict:
        with tempfile.TemporaryDirectory() as d:
            prog = Path(d) / "prog.py"
            prog.write_text(program, encoding="utf-8")
            # The sandbox runs as a non-root uid that differs from the host
            # uid that owns this temp mount, so grant other-read/traverse.
            os.chmod(d, 0o755)
            os.chmod(prog, 0o644)
            cmd = [
                "docker", "run", "--rm",
                "--network", "none",
                "--read-only",
                "--tmpfs", "/tmp:rw,size=64m",
                "--memory", self.memory, "--cpus", self.cpus,
                "--pids-limit", str(self.pids),
                "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges",
                "-v", f"{d}:/work:ro",
                "-w", "/work",
                self.image,
                "python", "-I", "-B", "/work/prog.py",
            ]
            return self._exec(cmd)

    # --- Local fallback ----------------------------------------------------
    def _run_local(self, program: str, task_id: str) -> dict:
        with tempfile.TemporaryDirectory() as d:
            prog = Path(d) / "prog.py"
            prog.write_text(program, encoding="utf-8")
            cmd = [sys.executable, "-I", "-B", str(prog)]
            return self._exec(cmd, cwd=d, env={"PATH": os.environ.get("PATH", "")})

    def _exec(self, cmd, cwd=None, env=None) -> dict:
        try:
            proc = subprocess.run(
                cmd, cwd=cwd, env=env, capture_output=True, text=True,
                timeout=self.timeout_s,
            )
            return {
                "exit_code": proc.returncode,
                "stdout": proc.stdout,
                "stderr": proc.stderr,
                "timed_out": False,
                "mode": self.mode,
            }
        except subprocess.TimeoutExpired as e:
            return {
                "exit_code": 124,
                "stdout": e.stdout or "",
                "stderr": (e.stderr or "") + "\n[timeout]",
                "timed_out": True,
                "mode": self.mode,
            }

    def run_python(self, program: str, task_id: str = "task") -> dict:
        if self.mode == "docker":
            return self._run_docker(program, task_id)
        return self._run_local(program, task_id)
