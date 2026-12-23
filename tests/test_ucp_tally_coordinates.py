import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.layout import decode_tally_fields, encode_tally_fields, tally_fields
from decimator_net.ucp_fixture import change_layout, layout_rows
from tools.ucp_tally_coordinates_trace import build

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path("/private/tmp/ucp-dmg-executable")


class TallyCoordinatesTests(unittest.TestCase):
    @unittest.skipUnless(BINARY.exists(), "requires pinned local UCP executable")
    def test_native_trace(self):
        trace = json.loads((ROOT / "docs/evidence/ucp306-tally-coordinates-v1.json").read_text())
        self.assertEqual(build(BINARY.read_bytes()), trace)
        self.assertEqual(trace["headings"], ["X", "Y", "Size"])

    def test_all_visible_models_preserve_and_restore(self):
        for prefix, (capacity, _, _) in fleet.VFA.items():
            if not fleet.tally_targets(prefix)[0]:
                continue
            serial = prefix + "001"
            raw = bytearray([0xa5] * 256)
            raw[:6] = raw[128:134] = bytes(6)
            original = encode_tally_fields(raw, capacity, {
                0: {"tally-x-offset": 20, "tally-y-offset": 40},
                1: {"tally-x-offset": 30, "tally-y-offset": 50}})
            for axis, baseline in (("x", 30), ("y", 50)):
                field = f"layout-window-2-tally-{axis}"
                row = next(r for r in layout_rows(serial, original) if r["field"] == field)
                self.assertTrue(row["editable"])
                self.assertEqual(row["ucp_label"], axis.upper())
                bit, width = tally_fields(capacity)[f"tally-{axis}-offset"]
                for value in (0, 100, 2047):
                    changed = change_layout(serial, original, field, str(value))
                    mask = ((1 << width) - 1) << (1024 + bit)
                    self.assertEqual((int.from_bytes(changed, "little") ^
                                      int.from_bytes(original, "little")) & ~mask, 0)
                    self.assertEqual(decode_tally_fields(changed, capacity)[1][f"tally-{axis}-offset"], value)
                    self.assertEqual(change_layout(serial, changed, field, str(baseline)), original)
                for value in ("2048", "-1", "01"):
                    with self.assertRaises(ValueError):
                        change_layout(serial, original, field, value)

    def test_large_baseline_and_absent_panel(self):
        original = encode_tally_fields(bytes(128), 4, {0: {"tally-x-offset": 101}})
        row = next(r for r in layout_rows("MQD001", original)
                   if r["field"] == "layout-window-1-tally-x")
        self.assertTrue(row["editable"])
        self.assertEqual(row["value"], "101")
        changed = change_layout("MQD001", original, row["field"], "10")
        self.assertEqual(change_layout("MQD001", changed, row["field"], "101"), original)
        self.assertFalse(any(r["field"] == row["field"] for r in layout_rows("MDA001", original)))
