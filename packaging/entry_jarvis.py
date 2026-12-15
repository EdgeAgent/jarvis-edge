"""PyInstaller entry point for Jarvis.exe.

Kept outside the ``jarvis`` package so the spec can point at a plain
script. When run from the source tree (a spec dry-check, debugging),
the repo root is put on sys.path so ``import jarvis`` resolves; in
the frozen bundle the package is already inside and the insert is a
no-op.

All behaviour lives in ``jarvis.launcher``: arguments -> the CLI;
no arguments -> first-run setup + brain/phone server (the
double-click desktop app).
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from jarvis.launcher import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
