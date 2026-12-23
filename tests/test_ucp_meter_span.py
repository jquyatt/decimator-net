import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.layout import decode_layout_fields, encode_layout_fields, layout_fields
from decimator_net.ucp_fixture import (LAYOUT_METER_SPANS, change_layout, layout_rows,
                                       normalize_columns)
from tools.ucp_meter_span_trace import build, OUTPUT

BINARY = Path("/private/tmp/ucp-dmg-executable")


class MeterSpanTests(unittest.TestCase):
    def test_named_meter_fields_preserve_and_restore(self):
        for prefix in fleet.VFA:
            capacity = fleet.VFA[prefix][0]
            serial = prefix + "001"
            base = encode_layout_fields(bytes(128 * capacity), capacity, {
                i: {"window-4c": 100, "window-50": 400, "window-54": 20,
                    "window-58": 1, "window-59": 0} for i in range(capacity)})
            for mode in range(4):
                for key, stored, value in (("meter-y", "window-54", "40"),
                                           ("meter-span", "window-59", "1")):
                    field = f"layout-window-{capacity}-{key}"
                    rows = {r["field"]: r for r in layout_rows(serial, base, mode)}
                    self.assertTrue(rows[field]["editable"])
                    old = rows[field]["value"]
                    changed = change_layout(serial, base, field, value, mode)
                    records = decode_layout_fields(changed, capacity)
                    self.assertEqual(records[-1][stored], int(value))
                    self.assertEqual(changed[:-128], base[:-128])
                    bit, width = layout_fields(capacity)[stored]
                    mask = ((1 << width) - 1) << bit
                    self.assertEqual(int.from_bytes(changed[-128:], "little") & ~mask,
                                     int.from_bytes(base[-128:], "little") & ~mask)
                    self.assertEqual(change_layout(serial, changed, field, old, mode), base)
                    self.assertFalse(next(r for r in layout_rows(serial, base)
                                          if r["field"] == field)["editable"])
                with self.assertRaises(ValueError):
                    change_layout(serial, base, f"layout-window-{capacity}-meter-span", "16", mode)
            row = next(r for r in layout_rows(serial, base, 3)
                       if r["field"] == "layout-window-1-meter-span")
            self.assertEqual([o["label"] for o in row["options"]], list(LAYOUT_METER_SPANS))

    def test_rejects_native_clamping(self):
        base = encode_layout_fields(bytes(128), 4, {0: {"window-54": 400}})
        with self.assertRaises(ValueError):
            change_layout("MQD001", base, "layout-window-1-meter-span", "2", 0)
        with self.assertRaises(ValueError):
            change_layout("MQD001", base, "layout-window-1-meter-y", "450", 0)
        fields = decode_layout_fields(base, 4)[0]
        self.assertEqual(normalize_columns(fields, 0), fields)

    @unittest.skipUnless(BINARY.exists(), "requires pinned UCP executable")
    def test_native_evidence(self):
        self.assertEqual(build(BINARY.read_bytes()), json.loads(OUTPUT.read_text()))
