#!/usr/bin/env python3
"""Print the canonical Jarvis test-count line — GENERATED, never typed.

Runs the full suite and prints the one line every document (HUD spec
contract, README) must quote verbatim:

    <N> tests ran, <P> passed, <S> skipped (<skip reasons>) — run
    <date> in ~/workspace/jarvis with `python3 scripts/test_count.py`

Usage: python3 scripts/test_count.py
"""
import io
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    suite = unittest.TestLoader().discover(str(ROOT / "tests"))
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=1).run(suite)
    ran = result.testsRun
    skipped = len(result.skipped)
    passed = ran - skipped - len(result.failures) - len(result.errors)
    reasons = "; ".join(sorted({reason for _test, reason in result.skipped}))
    line = (f"{ran} tests ran, {passed} passed, {skipped} skipped "
            f"({reasons}) — run {date.today().isoformat()} in "
            f"~/workspace/jarvis with `python3 scripts/test_count.py`")
    print(line)
    if not result.wasSuccessful():
        print(stream.getvalue(), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
