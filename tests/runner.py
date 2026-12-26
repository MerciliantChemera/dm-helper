"""Minimal test runner — no pytest.

Run all tests:
    from tests.runner import run_all
    summary = run_all()

Discovers modules in tests/ matching test_*.py, collects functions starting
with test_, runs each. A test passes if it returns without exception.
Returns a summary dict with total/passed/failed, plus human-readable text.
"""

import importlib
import pkgutil
import sys
import traceback
from pathlib import Path


def _discover_test_modules():
    here = Path(__file__).parent
    modules = []
    for entry in sorted(here.iterdir()):
        if entry.is_file() and entry.name.startswith("test_") and entry.suffix == ".py":
            mod_name = f"tests.{entry.stem}"
            try:
                mod = importlib.import_module(mod_name)
                # reload if already imported (so tests pick up edits within one session)
                mod = importlib.reload(mod)
                modules.append((entry.stem, mod))
            except Exception:
                # syntax error or import error inside the test file
                print(f"[test discovery] FAIL {mod_name}")
                traceback.print_exc()
    return modules


def _collect_tests(mod):
    tests = []
    for attr in dir(mod):
        if attr.startswith("test_") and callable(getattr(mod, attr)):
            tests.append((attr, getattr(mod, attr)))
    return tests


def run_all(verbose: bool = True) -> dict:
    modules = _discover_test_modules()
    total = 0
    passed = 0
    failed = 0
    failures: list[str] = []

    for mod_name, mod in modules:
        tests = _collect_tests(mod)
        for func_name, func in tests:
            total += 1
            label = f"{mod_name}::{func_name}"
            try:
                func()
                passed += 1
                if verbose:
                    pass
                    # print(f"PASS  {label}")
            except AssertionError as e:
                failed += 1
                msg = f"AssertionError: {e}" if str(e) else "AssertionError"
                failures.append(f"{label} — {msg}")
                if verbose:
                    pass
                    # print(f"FAIL  {label} — {msg}")
            except Exception as e:
                failed += 1
                failures.append(f"{label} — {type(e).__name__}: {e}")
                if verbose:
                    pass
                    # print(f"ERROR {label} — {type(e).__name__}: {e}")
                    traceback.print_exc()

    if total == 0:
        text = "Тестов нет."
    else:
        text = f"\nИтого: {passed}/{total} passed, {failed} failed"
        if failures:
            text += "\nFailures:\n" + "\n".join(f"  - {f}" for f in failures)

    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "failures": failures,
        "text": text,
    }
