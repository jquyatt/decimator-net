from pathlib import Path
import tempfile
import unittest

from tools.build_beta_bundle import write_sweep


class SweepTests(unittest.TestCase):
    def test_sweep_expands_window_instances(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_sweep(root)
            text = (root / "SWEEP.md").read_text()
        section = text.split("## VPA · DMON-16S", 1)[1].split("\n## ", 1)[0]
        for index in range(1, 17):
            for field in ("source", "umd", "text", "tsl", "meter-left", "meter-right"):
                self.assertEqual(section.count(f"| window-{index}-{field} |"), 1)
        self.assertIn("meter-pairs-left-all", section)
        for index in range(1, 17):
            for field in ("x", "y", "width", "height", "border-x", "border-y"):
                self.assertEqual(section.count(f"| layout-window-{index}-{field} |"), 1)
        self.assertIn("mixed or unmapped", text)

    def test_machine_plan_covers_all_sites_and_keeps_unsafe_controls_disabled(self):
        import json
        from tools.build_ucp_sweep import build, render, LEDGER, OUTPUT, SUMMARY
        ledger = json.loads(LEDGER.read_text())
        plan = build(ledger)
        self.assertEqual(plan, json.loads(OUTPUT.read_text()))
        self.assertEqual(render(plan), SUMMARY.read_text())
        for prefix, model in plan["models"].items():
            expected = {site["site"] for site in ledger["models"][prefix]["sites"]}
            actual = {site for row in model["controls"] for site in row["source_sites"]}
            self.assertEqual(actual, expected)
            controls = {row["control"]: row for row in model["controls"]}
            if "layout-write" in controls:
                self.assertEqual(controls["layout-write"]["disposition"], "disabled")
            if "auto-save" in controls:
                self.assertEqual(controls["auto-save"]["disposition"], "read-only")
            if prefix == "OBA":
                self.assertEqual(controls["tally-target"]["disposition"], "disabled")
            if "graticule-preset" in controls:
                self.assertEqual(controls["graticule-preset"]["disposition"], "conditional-candidate")
                self.assertEqual(set(controls["graticule-preset"]["action_values"]),
                                 {"anamorphic", "letterbox", "pillarbox"})
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_sweep(root)
            self.assertEqual(json.loads((root / "SWEEP-v1.json").read_text()), plan)
