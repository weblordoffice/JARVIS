"""Repository pre-commit helper checks (UTF-8 JSON, secret scan, conflict markers, pytest runner)."""

from __future__ import annotations

import json
import pathlib
import re
import sys

SECRET_PATTERNS = re.compile(
    r"(sk-[A-Za-z0-9]{20,}"
    r"|AIza[0-9A-Za-z\-_]{30,}"
    r"|EAGTyV[A-Za-z0-9]{10,}"
    r"|ghp_[A-Za-z0-9]{30,}"
    r"|-----BEGIN (?:RSA|EC|PRIVATE) KEY-----)"
)

CONFLICT_RE = re.compile(r"^(?:<{7}\s|={7}\r?$|>{7}\s)", re.MULTILINE)


def check_json(paths: list[str]) -> int:
    """Validate that every JSON file parses cleanly as UTF-8."""
    for path in paths:
        try:
            with pathlib.Path(path).open("r", encoding="utf-8") as handle:
                json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"Invalid UTF-8 JSON in {path}: {exc}", file=sys.stderr)
            return 1
    return 0


def check_secrets(paths: list[str]) -> int:
    """Block accidental commits containing API keys, bearer tokens, or private keys."""
    flagged: list[str] = []
    for path in paths:
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="ignore")
        if SECRET_PATTERNS.search(text):
            flagged.append(path)
    if flagged:
        print(f"Potential secret detected in: {', '.join(flagged)}", file=sys.stderr)
        return 1
    return 0


def check_conflicts(paths: list[str]) -> int:
    """Reject unresolved Git merge conflict markers."""
    flagged: list[str] = []
    for path in paths:
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="ignore")
        if CONFLICT_RE.search(text):
            flagged.append(path)
    if flagged:
        print(f"Unresolved merge conflict markers in: {', '.join(flagged)}", file=sys.stderr)
        return 1
    return 0


def run_pytest_if_present() -> int:
    """Execute pytest whenever unit or acceptance tests exist."""
    test_dirs = (pathlib.Path("tests"), pathlib.Path("backend/tests"))
    has_tests = any(d.exists() and any(d.rglob("test_*.py")) for d in test_dirs)
    if not has_tests:
        return 0
    import pytest

    return int(pytest.main([]))


def main(argv: list[str]) -> int:
    """Dispatch the requested pre-commit subcommand."""
    if len(argv) < 2:
        print("Usage: precommit_checks.py <json|secrets|conflicts|pytest> [files...]", file=sys.stderr)
        return 2
    mode, files = argv[1], argv[2:]
    if mode == "json":
        return check_json(files)
    if mode == "secrets":
        return check_secrets(files)
    if mode == "conflicts":
        return check_conflicts(files)
    if mode == "pytest":
        return run_pytest_if_present()
    print(f"Unknown precommit check mode: {mode}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
