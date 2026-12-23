import json
from pathlib import Path
import unittest

from decimator_net.layout import decode_layout_fields, encode_layout_fields, layout_fields
from decimator_net.ucp_fixture import FixtureSession, layout_rows, change_layout, LAYOUT_ASPECTS
from tools.ucp_kpa_format_trace import Image
from tools.ucp_vfa_layout_aspect_trace import OUTPUT, generate

ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / "UCP 3.0.6 ARM.app/Contents/MacOS/ucp"


class LayoutAspectTests(unittest.TestCase):
    def test_native_evidence_and_codes(self):
        trace = json.loads(OUTPUT.read_text())
        self.assertEqual(trace["labels"], ["HD In Aspect", "SD In Aspect", "16:9", "FILL", "4:3"])
        self.assertEqual([f["bits"] for f in trace["fields"]], [[0x2c, 2], [0x2e, 2]])
        for capacity in (4, 6, 9, 12, 16):
            for field in trace["fields"]:
                self.assertEqual(layout_fields(capacity)[field["field"]], tuple(field["bits"]))
        for field, (_, stored, site, options) in zip(trace["fields"], LAYOUT_ASPECTS.values(), strict=True):
            self.assertEqual((field["field"], field["site"], field["options"]), (stored, site, list(options)))

    @unittest.skipUnless(EXE.exists(), "pinned UCP executable unavailable")
    def test_pinned_native_ranges(self):
        image = Image(EXE.read_bytes())
        self.assertEqual(generate(image), json.loads(OUTPUT.read_text()))
        for site in (0x1006b4ba8, 0x1006b4c10):
            instruction = int.from_bytes(image.read(site, 4), "little")
            self.assertEqual(instruction >> 26, 0b100101)
            displacement = instruction & 0x3ffffff
            if displacement & (1 << 25):
                displacement -= 1 << 26
            self.assertEqual(site + 4 * displacement, 0x10068b410)
        for item in json.loads(OUTPUT.read_text())["unlabeled"]:
            address = int(item["callback_adr"], 16)
            instruction = int.from_bytes(image.read(address, 4), "little")
            self.assertEqual(instruction & 0x9f000000, 0x10000000)
            displacement = ((instruction >> 5) & 0x7ffff) << 2 | ((instruction >> 29) & 3)
            if displacement & (1 << 20):
                displacement -= 1 << 21
            self.assertEqual(address + displacement, int(item["handler"], 16))

    def test_session_changes_only_selected_bits_and_restores(self):
        for prefix, capacity in (("MQD", 4), ("VFA", 6), ("VPA", 16)):
            serial = prefix + "001"
            baseline = bytes(128 * capacity)
            session = FixtureSession({serial: b"GW" + bytes(510)}, {serial: baseline})
            for key, stored, maximum in (("hd-in-aspect", "window-10", 1),
                                         ("sd-in-aspect", "window-11", 2)):
                field = f"layout-window-{capacity}-{key}"
                for value in range(maximum + 1):
                    session.change(serial, field, str(value))
                    expected = encode_layout_fields(baseline, capacity, {capacity-1: {stored: value}})
                    self.assertEqual(session.layouts[serial], expected)
                    self.assertEqual(decode_layout_fields(expected, capacity)[-1][stored], value)
                    row = next(r for r in session.status()["devices"][0]["configuration"]["ucp_controls"]
                               if r["field"] == field)
                    self.assertEqual(row["value"], str(value))
                    session.change(serial, field, "0")
                    self.assertEqual(session.layouts[serial], baseline)
                with self.assertRaises(ValueError):
                    session.change(serial, field, str(maximum + 1))

    def test_unknown_code_is_read_only(self):
        payload = encode_layout_fields(bytes(128), 4, {0: {"window-10": 3}})
        field = "layout-window-1-hd-in-aspect"
        row = next(r for r in layout_rows("MQD001", payload) if r["field"] == field)
        self.assertFalse(row["editable"])
        with self.assertRaises(ValueError):
            change_layout("MQD001", payload, field, "0")
