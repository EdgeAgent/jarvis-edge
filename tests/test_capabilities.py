"""Gate-classification regression tests (panel fix A2, 2026-12-01).

The capability registry is the gate's enforcement point. It used to
default ``state_changing`` to False — fail-open: every newly wired
tool entered ungated unless someone remembered to flip the flag.
These tests pin the inverted, fail-closed behaviour:

- a Capability built without an explicit ``state_changing`` is gated;
- every registered capability carries a non-empty ``gate_rationale``;
- the registry's gated set is exactly the intended set.
"""
import unittest

from jarvis.capabilities import CAPABILITIES, Capability, inventory

INTENDED_GATED = {"schedule", "build", "run-systems", "outreach", "commerce"}
INTENDED_UNGATED = {"memory-recall", "memory-store", "web-search",
                    "news-search", "public-records", "web-scrape"}


class TestFailClosedDefault(unittest.TestCase):
    def test_capability_without_explicit_flag_is_gated(self):
        cap = Capability("brand-new-tool", "A tool nobody classified.",
                         "local",
                         gate_rationale="test: default must be gated")
        self.assertTrue(cap.state_changing)

    def test_gate_rationale_is_required(self):
        with self.assertRaises(ValueError):
            Capability("no-rationale", "Missing its classification reason.",
                       "local", False)


class TestRegistryClassification(unittest.TestCase):
    def test_every_capability_has_a_gate_rationale(self):
        for cap in CAPABILITIES:
            self.assertTrue(cap.gate_rationale.strip(),
                            f"{cap.name} has an empty gate_rationale")

    def test_gated_set_matches_the_intended_set(self):
        gated = {c.name for c in CAPABILITIES if c.state_changing}
        ungated = {c.name for c in CAPABILITIES if not c.state_changing}
        self.assertEqual(gated, INTENDED_GATED)
        self.assertEqual(ungated, INTENDED_UNGATED)

    def test_inventory_carries_the_classification(self):
        for entry in inventory():
            self.assertIn(entry["name"], INTENDED_GATED | INTENDED_UNGATED)
            self.assertEqual(entry["state_changing"],
                             entry["name"] in INTENDED_GATED)
            self.assertTrue(entry["gate_rationale"].strip())


if __name__ == "__main__":
    unittest.main()
