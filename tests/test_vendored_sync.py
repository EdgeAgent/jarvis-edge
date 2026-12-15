"""Vendored-core drift check (panel item 1 / N0, Round 2 2026-12-01).

The Robot Orchestra tree vendors this package at
``robot-orchestra-v2-build/apps/desktop/jarvis-core/jarvis/``. Round 1's
fixes silently never reached that tree because nothing failed on
drift. This test is that failure: when the RO tree is present on disk,
every source file here must be byte-identical to the vendored copy.
When the RO tree is absent (e.g. a standalone clone), it skips.

Fix drift by running, from the RO tree:
    node apps/desktop/scripts/sync-jarvis-core.cjs
Never edit the vendored copy by hand.
"""
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "jarvis"
VENDORED = (Path(__file__).resolve().parent.parent.parent
            / "robot-orchestra-v2-build" / "apps" / "desktop"
            / "jarvis-core" / "jarvis")


def _files(root: Path):
    return {p.relative_to(root) for p in root.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
            and p.suffix != ".pyc"}


@unittest.skipUnless(VENDORED.is_dir(),
                     "RO tree not present on disk — drift check skipped")
class TestVendoredSync(unittest.TestCase):
    def test_vendored_core_matches_source(self):
        src, ven = _files(SOURCE), _files(VENDORED)
        problems = []
        for rel in sorted(src - ven):
            problems.append(f"missing in vendored copy: {rel}")
        for rel in sorted(ven - src):
            problems.append(f"extra in vendored copy: {rel}")
        for rel in sorted(src & ven):
            if (SOURCE / rel).read_bytes() != (VENDORED / rel).read_bytes():
                problems.append(f"differs: {rel}")
        self.assertEqual(
            problems, [],
            "Vendored Jarvis core has DRIFTED from source:\n"
            + "\n".join(problems)
            + "\nFix: cd ~/workspace/robot-orchestra-v2-build && "
              "node apps/desktop/scripts/sync-jarvis-core.cjs")


if __name__ == "__main__":
    unittest.main()
