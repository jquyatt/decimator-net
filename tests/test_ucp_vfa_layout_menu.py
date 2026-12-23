import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from decimator_net.ucp_fixture import control_rows
from tools.ucp_vfa_layout_menu_trace import build, OUTPUT, Image


BINARY = Path("UCP 3.0.6 ARM.app/Contents/MacOS/ucp")


class VfaLayoutMenuTests(unittest.TestCase):
    def test_labels_mask_readback_and_restore(self):
        evidence = json.loads(OUTPUT.read_text())
        raw = bytearray(b"GW" + bytes(510))
        raw[0x36] = 0xe0
        for prefix in sorted(fleet.VFA):
            serial = prefix + "001"
            backend = FixtureBackend(serial, raw)
            row = next(r for r in control_rows(prefix, raw) if r["field"] == "layout")
            self.assertEqual(row["options"], [
                {"value": item["value"], "label": item["label"]} for item in evidence["items"]])
            for value in ("9", "32"):
                fleet.set_control(serial, "layout", value, backend=backend)
                self.assertEqual(backend.raw[0x36], 0xe0 | (int(value) - 1))
                self.assertEqual(backend.raw[:0x36], raw[:0x36])
                self.assertEqual(backend.raw[0x37:], raw[0x37:])
                row = next(r for r in control_rows(prefix, backend.raw) if r["field"] == "layout")
                self.assertEqual(row["value"], value)
                fleet.set_control(serial, "layout", "1", backend=backend)
                self.assertEqual(backend.raw, raw)
            with self.assertRaises(ValueError):
                fleet.set_control(serial, "layout", "33", backend=backend)

    def test_non_multiview_gate(self):
        prefix = next(p for p in fleet.MODELS if p not in fleet.VFA)
        serial = prefix + "001"
        backend = FixtureBackend(serial, b"GW" + bytes(510))
        with self.assertRaises(ValueError):
            fleet.set_control(serial, "layout", "2", backend=backend)
        self.assertFalse(backend.writes)

    @unittest.skipUnless(BINARY.exists(), "requires pinned UCP executable")
    def test_native_evidence(self):
        self.assertEqual(build(Image(BINARY.read_bytes())), json.loads(OUTPUT.read_text()))
