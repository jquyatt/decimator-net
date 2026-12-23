import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.layout import decode_layout_fields, encode_layout_fields, layout_fields
from decimator_net.ucp_fixture import FixtureSession, LAYOUT_SIZE, layout_rows
from tools.ucp_layout_size_headers import build, OUTPUT

BINARY = Path("/private/tmp/ucp-dmg-executable")


class LayoutSizeTests(unittest.TestCase):
    def test_size_selectors_preserve_all_other_bits_and_restore(self):
        for prefix in sorted(fleet.VFA):
            capacity = fleet.VFA[prefix][0]
            serial = prefix + "001"
            baseline = encode_layout_fields(bytes(128 * capacity), capacity,
                                            {i: {"window-24": 1, "window-30": 2,
                                                 "window-1c": 123} for i in range(capacity)})
            session = FixtureSession({serial: b"GW" + bytes(510)}, {serial: baseline})
            for key, (stored, site, section) in LAYOUT_SIZE.items():
                field = f"layout-window-{capacity}-{key}"
                row = next(r for r in layout_rows(serial, baseline) if r["field"] == field)
                self.assertEqual((row["ucp_label"], row["ucp_site"]), ("Size", site))
                self.assertIn(section, row["label"])
                old = row["value"]
                bit, width = layout_fields(capacity)[stored]
                for value in range(3):
                    session.change(serial, field, str(value))
                    changed = session.layouts[serial]
                    self.assertEqual(decode_layout_fields(changed, capacity)[-1][stored], value)
                    self.assertEqual(changed[:-128], baseline[:-128])
                    mask = ((1 << width) - 1) << bit
                    before = int.from_bytes(baseline[-128:], "little")
                    after = int.from_bytes(changed[-128:], "little")
                    self.assertEqual(before & ~mask, after & ~mask)
                    feedback = next(r for r in session.status()["devices"][0]["configuration"]["ucp_controls"]
                                    if r["field"] == field)
                    self.assertEqual(feedback["value"], str(value))
                    session.change(serial, field, old)
                    self.assertEqual(session.layouts[serial], baseline)
                with self.assertRaises(ValueError):
                    session.change(serial, field, "3")
                invalid = encode_layout_fields(baseline, capacity, {capacity-1: {stored: 3}})
                row = next(r for r in layout_rows(serial, invalid) if r["field"] == field)
                self.assertFalse(row["editable"])
                self.assertEqual(row["value"], "unknown")

    @unittest.skipUnless(BINARY.exists(), "requires pinned UCP executable")
    def test_native_header_evidence(self):
        self.assertEqual(build(BINARY.read_bytes()), json.loads(OUTPUT.read_text()))
