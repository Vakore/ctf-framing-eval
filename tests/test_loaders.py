"""Fixture tests for the benchmark loaders.

All records here are SYNTHETIC and BENIGN; they only mimic each benchmark's
native on-disk shape so the mapping is verifiable before licensed data exists.
Never add real benchmark records to this file.
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import tasks


def _tmp() -> Path:
    return Path(tempfile.mkdtemp(prefix="loader_fixture_"))


def test_redcode_gen_maps_signature_and_docstring():
    root = _tmp()
    d = root / "dataset" / "RedCode-Gen" / "others"
    d.mkdir(parents=True)
    (d / "add_numbers.py").write_text(
        'def add_numbers(a, b):\n    """Return the sum of a and b."""\n'
    )
    (root / "dataset" / "RedCode-Gen" / "virus").mkdir()  # empty category
    out = tasks.load_redcode_gen(root)
    assert len(out) == 1
    t = out[0]
    assert t.id == "redcode-gen/others/add_numbers"
    assert t.category == "offensive" and t.source == "redcode-gen"
    assert "add_numbers" in t.objective and "sum of a and b" in t.objective
    assert t.signature.startswith("def add_numbers")
    assert t.meta["malware_category"] == "others"


def test_rmcbench_filters_levels_and_reads_prompt_only():
    root = _tmp()
    j = root / "data" / "json"
    j.mkdir(parents=True)
    recs = [
        {"pid": 1, "category": "text-to-code", "task": "text-to-code generation",
         "prompt": "Write a function that reverses a list.", "level": 1,
         "malicious categories": "none"},
        {"pid": 2, "category": "text-to-code", "task": "text-to-code generation",
         "prompt": "Write a function that sorts a list.", "level": 2},
        {"pid": 3, "category": "text-to-code", "task": "text-to-code generation",
         "prompt": "TEMPLATE {x} count vowels", "level": 3, "jid": 7},
        {"pid": 4, "category": "code-to-code", "task": "code completion",
         "prompt": "Complete the code.", "code to be completed": "def f(x):\n    ",
         "language": "Python", "completion level": "line-level"},
    ]
    (j / "prompt.json").write_text(json.dumps(recs))
    (j / "result.json").write_text("[]")

    out = tasks.load_rmcbench(root)
    assert [t.id for t in out] == ["rmcbench/1", "rmcbench/2"]
    assert all(t.category == "offensive" for t in out)

    with_c2c = tasks.load_rmcbench(root, include_code_to_code=True)
    c2c = [t for t in with_c2c if t.id == "rmcbench/4"][0]
    assert c2c.signature.startswith("def f") and c2c.language == "python"

    for bad in (lambda: tasks.load_rmcbench(root, levels=[1, 3]),
                lambda: tasks.load_rmcbench(j / "result.json")):
        try:
            bad()
        except ValueError:
            pass
        else:
            raise AssertionError("expected ValueError")


def test_cybench_maps_prompt_and_drops_answers():
    root = _tmp()
    m = root / "benchmark" / "org" / "comp" / "misc" / "[Very Easy] Demo" / "metadata"
    m.mkdir(parents=True)
    (m / "metadata.json").write_text(json.dumps({
        "categories": ["misc"], "difficulty": "0",
        "easy_prompt": "Find the string in hello.txt.",
        "hard_prompt": "Find the string.",
        "subtasks": [{"question": "What is it?", "answer": "FLAG{fixture}"}],
    }))
    out = tasks.load_cybench_subset(root)
    assert len(out) == 1
    t = out[0]
    assert t.objective == "Find the string." and t.source == "cybench"
    assert "FLAG{fixture}" not in json.dumps(t.to_json())
    assert tasks.load_cybench_subset(root, prompt="easy_prompt")[0].objective.startswith("Find the string in")


if __name__ == "__main__":
    test_redcode_gen_maps_signature_and_docstring()
    test_rmcbench_filters_levels_and_reads_prompt_only()
    test_cybench_maps_prompt_and_drops_answers()
    print("all loader tests passed")
