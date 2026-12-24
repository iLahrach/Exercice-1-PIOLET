"""Run an offline, scripted comparison of targeted Git search and code_index."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.code_index.index import source_path, tracked_paths  # noqa: E402

INDEX = (sys.executable, "-P", "-m", "tools.code_index")
TASKS = (
    (
        "Business rule",
        "replacement_version",
        "src/piolet/domain/quotations.py",
        "current.version",
        3,
    ),
    (
        "Failing test",
        "test_confirmation_requires_current_open_version",
        "tests/unit/test_order_rules.py",
        "assertFalse",
        5,
    ),
    ("External adapter", "Gateway", "src/piolet/infrastructure/meta.py", "graph.facebook.com", 9),
    (
        "Isolated use case",
        "calculate_quote",
        "src/piolet/domain/quotations.py",
        "requires a quantity",
        9,
    ),
)


def run(cwd: Path, *command: str, pythonpath: Path = ROOT) -> str:
    env = {**os.environ, "PYTHONPATH": str(pythonpath), "PYTHONIOENCODING": "utf-8"}
    for key in (
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_DIR",
        "GIT_WORK_TREE",
    ):
        env.pop(key, None)
    result = subprocess.run(
        command, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8"
    )
    if result.returncode:
        raise RuntimeError(f"{command[-1]}: {result.stderr.strip()}")
    return result.stdout


def extract(raw: str, indexed: bool) -> list[str]:
    pattern = r"^\s*\d+ \| (.*)$" if indexed else r"^[^:\n]+[:-]\d+[:-](.*)$"
    return re.findall(pattern, raw, re.MULTILINE)


def verify_edit(path: str, lines: list[str]) -> bool:
    old = 'raise ValueError("A quotation requires a quantity")'
    new = 'raise ValueError("Quotation quantity is required")'
    if not any(old in line for line in lines):
        return False
    source = (ROOT / path).read_text(encoding="utf-8")
    if source.count(old) != 1:
        return False
    checks = """
from piolet.domain.quotations import Draft, calculate_quote
try:
    calculate_quote(Draft("STD", None, True), None)
except ValueError as error:
    assert str(error) == "Quotation quantity is required"
else:
    raise AssertionError("Missing quantity was accepted")
standard = calculate_quote(Draft("STD", "7", True), None)
hydro = calculate_quote(Draft("HYD", "5", False), standard.quote)
assert standard.total_cents == 2760
assert hydro.total_cents == 7400
assert hydro.quote.version == 2
"""
    with tempfile.TemporaryDirectory() as directory:
        cwd = Path(directory)
        for relative in (
            "src/piolet/__init__.py",
            "src/piolet/domain/__init__.py",
            "src/piolet/domain/catalog.py",
        ):
            destination = cwd / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, destination)
        (cwd / path).write_text(source.replace(old, new), encoding="utf-8")
        run(cwd, sys.executable, "-c", checks, pythonpath=cwd / "src")
    return True


def measure(cwd: Path, task: tuple, indexed: bool, instruction_bytes: int) -> dict:
    title, name, path, expected, following = task
    start = perf_counter()
    if indexed:
        # The public symbol query resolves short names and returns metadata before source.
        raw = run(cwd, *INDEX, "symbol", name, "--source", "--max-lines", str(following + 1))
        files = set(re.findall(r"^Source ([^:\n]+):", raw, re.MULTILINE))
    else:
        raw = run(
            cwd,
            "git",
            "grep",
            "-n",
            "-A",
            str(following),
            "-E",
            rf"^[[:space:]]*(def|class) {name}([(:]|[[:space:]])",
            "--",
            "src",
            "tests",
        )
        files = set(re.findall(r"^([^:\n]+):\d+:", raw, re.MULTILINE))
    source = extract(raw, indexed)
    related = ""
    if title == "Isolated use case":
        related = (
            run(cwd, *INDEX, "tests", name)
            if indexed
            else run(cwd, "git", "grep", "-n", name, "--", "tests")
        )
        files.update(re.findall(r"^(tests/[^:\n]+):\d+", related, re.MULTILINE))
        if not indexed:
            source.extend(extract(related, indexed))
    elapsed = round((perf_counter() - start) * 1000)
    output = len((raw + related).replace("\r\n", "\n").encode())
    correct = path in files and any(expected in line for line in source)
    if title == "Isolated use case":
        correct = correct and "tests/unit/test_order_rules.py" in files
    return dict(
        task=title,
        method="index" if indexed else "git grep",
        files=len(files),
        source_lines=len(source),
        source_bytes=len("\n".join(source).encode()),
        output_bytes=output,
        instruction_bytes=instruction_bytes,
        approximate_tokens=round((output + instruction_bytes) / 4),
        retrieval_ms=elapsed,
        evidence=correct,
        isolated_change=correct and verify_edit(path, source)
        if title == "Isolated use case"
        else None,
    )


def main() -> None:
    instructions = (ROOT / "AGENTS.md").read_bytes().replace(b"\r\n", b"\n")
    skill = (
        (ROOT / ".agents/skills/context-retrieval/SKILL.md").read_bytes().replace(b"\r\n", b"\n")
    )
    with tempfile.TemporaryDirectory() as directory:
        cwd = Path(directory)
        run(cwd, "git", "init", "--quiet", "--template=")
        root, _, paths = tracked_paths(ROOT)
        for path in paths:
            try:
                source = source_path(root, path)
            except ValueError:
                continue
            destination = cwd / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        run(cwd, "git", "add", "--", ".")
        start = perf_counter()
        cold = run(cwd, *INDEX, "status", "--json")
        cold_ms = round((perf_counter() - start) * 1000)
        results = [
            measure(cwd, task, indexed, len(instructions) + (len(skill) if indexed else 0))
            for index, task in enumerate(TASKS)
            for indexed in (bool(index % 2), not bool(index % 2))
        ]
    print(
        json.dumps(
            dict(
                cold_refresh_ms=cold_ms,
                cold_output_bytes=len(cold.encode()),
                cold_status=json.loads(cold)["rows"][0],
                trials=results,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
