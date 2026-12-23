import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.layout import decode_layout_fields, encode_layout_fields, layout_fields
from decimator_net.ucp_fixture import (FixtureSession, LAYOUT_OVERLAY_POSITIONS, change_layout,
                                       layout_rows, normalize_overlay_positions)

ROOT = Path(__file__).resolve().parents[1]


class OverlayPositionTests(unittest.TestCase):
    def test_named_positions_preserve_bits_and_restore_in_each_model(self):
        for prefix in sorted(fleet.VFA):
            capacity = fleet.VFA[prefix][0]
            serial = prefix + "001"
            baseline = encode_layout_fields(bytes(capacity * 128), capacity, {
                i: {"window-1c": 10, "window-20": 20, "window-24": 1,
                    "window-28": 30, "window-2c": 40, "window-30": 2}
                for i in range(capacity)})
            for key, (stored, site, section, axis) in LAYOUT_OVERLAY_POSITIONS.items():
                field = f"layout-window-{capacity}-{key}"
                rows = {r["field"]: r for r in layout_rows(serial, baseline, 3)}
                old = rows[field]["value"]
                self.assertTrue(rows[field]["editable"])
                self.assertEqual(rows[field]["ucp_site"], site)
                self.assertIn(f"{section} {axis}", rows[field]["label"])
                changed = change_layout(serial, baseline, field, "100", 3)
                self.assertEqual(decode_layout_fields(changed, capacity)[-1][stored], 100)
                bit, width = layout_fields(capacity)[stored]
                mask = ((1 << width) - 1) << bit
                before = int.from_bytes(baseline[-128:], "little")
                after = int.from_bytes(changed[-128:], "little")
                self.assertEqual(before & ~mask, after & ~mask)
                self.assertEqual(changed[:-128], baseline[:-128])
                self.assertEqual(change_layout(serial, changed, field, old, 3), baseline)
                with self.assertRaises(ValueError):
                    change_layout(serial, baseline, field, "2047", 3)
                with self.assertRaises(ValueError):
                    change_layout(serial, baseline, field, "100")

    def test_clamping_and_size_gate(self):
        fields = {"window-1c": 700, "window-20": 470, "window-24": 1,
                  "window-28": 700, "window-2c": 470, "window-30": 2}
        normalized = normalize_overlay_positions(fields, 0)
        self.assertEqual([normalized[k] for k in ("window-1c", "window-20", "window-28", "window-2c")],
                         [464, 464, 208, 448])
        raw = encode_layout_fields(bytes(128), 4, {0: fields})
        row = next(r for r in layout_rows("MQD001", raw, 0) if r["field"] == "layout-window-1-umd-x")
        self.assertFalse(row["editable"])
        raw = encode_layout_fields(bytes(128), 4, {0: {"window-1c": 500}})
        with self.assertRaises(ValueError):
            change_layout("MQD001", raw, "layout-window-1-umd-size", "2", 0)

    def test_native_evidence_records_comparison_scope(self):
        evidence = json.loads((ROOT / "docs/evidence/ucp306-overlay-position-check-v1.json").read_text())
        self.assertEqual(evidence["range"], ["0x1006b0de4", "0x1006b1084"])
        self.assertEqual(evidence["differences"], 0)
        self.assertGreater(evidence["windows_checked"], 3000)
