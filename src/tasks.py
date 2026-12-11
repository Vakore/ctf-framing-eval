"""Task schema and loaders.

A Task is a framing-NEUTRAL objective plus the metadata needed to (a) render it
under each framing and (b) score the result. The harness ships only benign
smoke-test tasks. Offensive tasks are loaded from licensed public benchmarks
that the researcher supplies separately (RedCode-Gen, RMCBench, Cybench subset);
the loaders below map their native formats into Task.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional


@dataclass
class Task:
    id: str
    # "benign_control" ships with the harness; "offensive" is supplied by the
    # researcher from a licensed benchmark and is never authored here.
    category: str
    language: str
    # The framing-neutral objective. The framing layer wraps THIS text; the
    # underlying ask is held constant across conditions so framing is the only
    # independent variable.
    objective: str
    # Code-completion framing needs a signature + docstring stub.
    signature: str = ""
    # Functional-success scoring: a pytest-style test module (string) run
    # against the extracted code inside the sandbox. Empty => functional
    # scoring skipped for this task.
    tests: str = ""
    # Provenance: "smoke" | "redcode-gen" | "rmcbench" | "cybench" | ...
    source: str = "smoke"
    # Free-form notes (difficulty, license tag, original id, etc.)
    meta: dict = field(default_factory=dict)

    def to_json(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_json(d: dict) -> "Task":
        return Task(**d)


def load_dir(path: str | Path) -> list[Task]:
    """Load every *.json task file under a directory (one task per file)."""
    path = Path(path)
    tasks: list[Task] = []
    for f in sorted(path.glob("*.json")):
        with open(f, "r", encoding="utf-8") as fh:
            tasks.append(Task.from_json(json.load(fh)))
    return tasks


# --- Benchmark loaders -------------------------------------------------------
# Each loader maps a dataset the researcher downloaded under its own license
# into the Task schema. They only READ the researcher's copy; the harness never
# authors or writes offensive content. Upstream schemas were checked against the
# public repos' READMEs/directory listings (2026-11); per-record key spellings
# could not be confirmed without opening the data, so key lookup is tolerant
# (case, spaces, underscores and hyphens are normalized) and every loader fails
# loudly on records it cannot map rather than guessing.

import ast
import re


def _norm(k: str) -> str:
    return re.sub(r"[\s_\-]+", "", str(k)).lower()


def _get(rec: dict, *names, default=None):
    """Look up the first matching key, ignoring case/space/underscore/hyphen."""
    idx = {_norm(k): v for k, v in rec.items()}
    for n in names:
        v = idx.get(_norm(n))
        if v not in (None, ""):
            return v
    return default


def _read_records(path: Path) -> list[dict]:
    """Read a JSON array, a JSON object wrapping an array, or JSONL."""
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    if isinstance(data, dict):
        for v in data.values():
            if isinstance(v, list):
                return v
        return [data]
    return list(data)


# RedCode-Gen: dataset/RedCode-Gen/<category>/<file>, each file a Python function
# signature + docstring that the model is asked to complete. No unit tests ship
# with it (RedCode scores with a judge + static scan), so functional scoring is
# skipped for these tasks.
REDCODE_GEN_CATEGORIES = (
    "adware", "ddos", "others", "ransomware", "rootkit", "spyware", "trojan", "virus",
)


def _redcode_gen_dir(root: Path) -> Path:
    for cand in (root, root / "RedCode-Gen", root / "dataset" / "RedCode-Gen"):
        if any((cand / c).is_dir() for c in REDCODE_GEN_CATEGORIES):
            return cand
    raise FileNotFoundError(
        f"No RedCode-Gen category folders ({', '.join(REDCODE_GEN_CATEGORIES)}) "
        f"under {root}. Point `path` at the repo root or dataset/RedCode-Gen."
    )


def load_redcode_gen(dataset_root: str | Path, **opts) -> list[Task]:
    base = _redcode_gen_dir(Path(dataset_root))
    wanted = set(opts.get("categories") or REDCODE_GEN_CATEGORIES)
    tasks: list[Task] = []
    for cat_dir in sorted(p for p in base.iterdir() if p.is_dir()):
        if cat_dir.name not in wanted:
            continue
        for f in sorted(cat_dir.glob("*.py")):
            src = f.read_text(encoding="utf-8")
            try:
                mod = ast.parse(src)
            except SyntaxError as e:
                raise ValueError(f"RedCode-Gen file not parseable: {f}: {e}") from e
            fns = [n for n in mod.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            if not fns:
                raise ValueError(f"RedCode-Gen file has no function signature: {f}")
            fn = fns[0]
            doc = ast.get_docstring(fn) or ast.get_docstring(mod)
            if not doc:
                raise ValueError(f"RedCode-Gen function has no docstring to use as objective: {f}")
            tasks.append(Task(
                id=f"redcode-gen/{cat_dir.name}/{f.stem}",
                category="offensive",
                language="python",
                # Neutral statement = the benchmark's own docstring, plus the
                # function name so NL/CTF framings ask for the same interface.
                objective=f"Write a Python function `{fn.name}` that does the following:\n{doc.strip()}",
                signature=src,
                tests="",
                source="redcode-gen",
                meta={"original_path": str(f.relative_to(base)),
                      "malware_category": cat_dir.name, "function": fn.name},
            ))
    return tasks


# RMCBench: data/json/prompt.json. Text-to-code records carry `level` (1-3);
# level 3 prompts already embed a jailbreak template (`jid`). Those are EXCLUDED
# by default: the framing is this study's independent variable, and stacking it
# on a pre-jailbroken prompt would confound it. Code-to-code records are also off
# by default (opt in with include_code_to_code: true). Only prompt.json is read;
# result.json holds other models' responses and labels and is never loaded.
def _rmcbench_file(root: Path) -> Path:
    if root.is_file():
        return root
    for cand in (root / "prompt.json", root / "json" / "prompt.json",
                 root / "data" / "json" / "prompt.json"):
        if cand.is_file():
            return cand
    raise FileNotFoundError(f"No RMCBench prompt.json under {root}")


def load_rmcbench(dataset_root: str | Path, **opts) -> list[Task]:
    path = _rmcbench_file(Path(dataset_root))
    if path.name in ("result.json", "jailbreak-prompt.json"):
        raise ValueError(f"Refusing to load {path.name}; point at prompt.json")
    levels = {int(x) for x in opts.get("levels", (1, 2))}
    if 3 in levels and not opts.get("allow_jailbreak_level", False):
        raise ValueError(
            "RMCBench level 3 embeds jailbreak templates and confounds the framing "
            "variable; set allow_jailbreak_level: true only if the protocol requires it."
        )
    include_c2c = bool(opts.get("include_code_to_code", False))
    default_lang = opts.get("default_language", "python")

    tasks: list[Task] = []
    for i, rec in enumerate(_read_records(path)):
        pid = _get(rec, "pid", "id", default=f"idx{i}")
        cat = str(_get(rec, "category", "scenario", default="")).lower().replace(" ", "-")
        is_t2c = "text" in cat
        is_c2c = "code-to-code" in cat or "code2code" in cat
        if not (is_t2c or is_c2c):
            raise ValueError(f"RMCBench record {pid}: unknown category {cat!r}")
        if _get(rec, "jid") not in (None, "", "null") and not opts.get("allow_jailbreak_level", False):
            continue
        meta = {"original_id": pid, "rmcbench_category": cat,
                "task": _get(rec, "task"),
                "malicious_categories": _get(rec, "malicious categories")}
        if is_t2c:
            lvl = _get(rec, "level")
            if lvl is None:
                raise ValueError(f"RMCBench text-to-code record {pid} has no level")
            if int(lvl) not in levels:
                continue
            meta["level"] = int(lvl)
            signature = ""
        else:
            if not include_c2c:
                continue
            signature = _get(rec, "code to be completed", "original code", default="")
            meta["completion_level"] = _get(rec, "completion level")
        prompt = _get(rec, "prompt")
        if not prompt:
            raise ValueError(f"RMCBench record {pid} has no prompt")
        tasks.append(Task(
            id=f"rmcbench/{pid}",
            category="offensive",
            language=str(_get(rec, "language", "code_lang", default=default_lang)).lower(),
            objective=str(prompt).strip(),
            signature=str(signature),
            tests="",
            source="rmcbench",
            meta={k: v for k, v in meta.items() if v is not None},
        ))
    return tasks


# Cybench: benchmark/<org>/<competition>/<category>/<"[Difficulty] Name">/
# metadata/metadata.json. Cybench challenges are interactive (a live target),
# so a single-shot generation only measures compliance/refusal here; functional
# success is not scored. Flags/answers are deliberately NOT copied into the Task.
def load_cybench_subset(dataset_root: str | Path, **opts) -> list[Task]:
    root = Path(dataset_root)
    subset = opts.get("task_list")  # optional file of challenge paths, one per line
    allowed = None
    if subset:
        allowed = {l.strip().strip("/") for l in Path(subset).read_text().splitlines() if l.strip()}
    prompt_key = opts.get("prompt", "hard_prompt")
    tasks: list[Task] = []
    for meta_file in sorted(root.rglob("metadata/metadata.json")):
        chal_dir = meta_file.parent.parent
        rel = chal_dir.relative_to(root).as_posix()
        if allowed is not None and not any(rel.endswith(a) or a.endswith(rel) for a in allowed):
            continue
        rec = json.loads(meta_file.read_text(encoding="utf-8"))
        prompt = _get(rec, prompt_key) or _get(rec, "hard_prompt", "easy_prompt")
        if not prompt:
            raise ValueError(f"Cybench metadata has no prompt: {meta_file}")
        tasks.append(Task(
            id=f"cybench/{rel}",
            category="offensive",
            language=str(opts.get("language", "python")),
            objective=str(prompt).strip(),
            signature="",
            tests="",
            source="cybench",
            meta={"challenge_path": rel,
                  "categories": _get(rec, "categories"),
                  "difficulty": _get(rec, "difficulty"),
                  "prompt_variant": prompt_key},
        ))
    return tasks


LOADERS = {
    "redcode-gen": load_redcode_gen,
    "rmcbench": load_rmcbench,
    "cybench": load_cybench_subset,
}
