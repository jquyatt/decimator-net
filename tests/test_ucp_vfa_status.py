import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.ucp_fixture import FixtureSession, control_rows
from tools.ucp_kpa_format_trace import Image
from tools.ucp_vfa_status_trace import OUTPUT, generate
from tools.ucp_vfa_format_trace import ENTRY, END, generate as generate_formats
from tools.ucp_kpa_format_trace import load_instructions, trace

BINARY = Path("/private/tmp/ucp-dmg-executable")


class VfaStatusTests(unittest.TestCase):
    def test_raw_status_pairs_are_read_only_and_model_scoped(self):
        raw = bytearray(b"GW" + bytes(510))
        raw[0x10:0x14] = bytes.fromhex("1234abcd")
        for prefix, (count, _, _) in fleet.VFA.items():
            rows = {r["field"]: r for r in control_rows(prefix, raw)
                    if r["field"].startswith("status-format-")}
            self.assertEqual(len(rows), count * 2)
            self.assertEqual(rows["status-format-1-bytes"]["value"], "1234")
            self.assertEqual(rows["status-format-2-bytes"]["value"], "abcd")
            self.assertEqual(rows["status-format-1"]["value"], "SD 720x576i50")
            self.assertTrue(all(not r["editable"] and r["ucp_label"] is None for r in rows.values()))
            session = FixtureSession({prefix + "001": raw})
            with self.assertRaises(ValueError):
                session.change(prefix + "001", "status-format-1-bytes", "0000")
            self.assertEqual(bytes(session.images[prefix + "001"]), bytes(raw))
        self.assertFalse(any(k.startswith("status-format-") for k in fleet.decode_controls("KPA", raw)))

    def test_native_format_values_and_ignored_bits(self):
        for low, high, expected in ((0, 0, "Unlocked"), (0x40, 4, "SD 720x480i59.94"),
                                    (0x53, 6, "HD 1920x1080psf24")):
            for ignored in range(0, 256, 8):
                self.assertEqual(fleet.vfa_native_format(low, high | ignored), expected)
        for low, high in ((-1, 0), (0, 256)):
            with self.assertRaises(ValueError):
                fleet.vfa_native_format(low, high)

    @unittest.skipUnless(BINARY.exists(), "requires pinned local UCP executable and otool")
    def test_reproduce_native_format_table(self):
        data = BINARY.read_bytes()
        image = Image(data)
        code = load_instructions(BINARY, ENTRY, END)
        table = generate_formats(data, image, code)
        self.assertEqual(table, fleet._vfa_formats())
        for low in range(0, 256, 17):
            for high in (0x80, 0x85, 0xff):
                self.assertEqual(trace(image, code, low, high, ENTRY)[0],
                                 fleet.vfa_native_format(low, high))

    @unittest.skipUnless(BINARY.exists(), "requires pinned local UCP executable")
    def test_reproduce_native_trace(self):
        self.assertEqual(generate(Image(BINARY.read_bytes())), json.loads(OUTPUT.read_text()))
