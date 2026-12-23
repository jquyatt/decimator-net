import json
from pathlib import Path
import unittest

from tools.ucp_kpa_format_trace import Image
from tools.ucp_vfa_transmit_trace import OUTPUT, generate

BINARY = Path("/private/tmp/ucp-dmg-executable")


class TransmitTraceTests(unittest.TestCase):
    def test_recorded_command_is_not_an_editable_setting(self):
        data = json.loads(OUTPUT.read_text())
        self.assertEqual(data["heading"].strip(), "Test Transmit")
        self.assertEqual(data["transmit"]["address"], "0x300 | ((tag >> 3) & 1)")
        self.assertFalse(data["transmit"]["editable"])
        self.assertFalse(data["meter_pair"]["editable"])
        self.assertEqual(data["meter_pair"]["headings"], ["Pairs on Left", "Pairs on Right"])

    @unittest.skipUnless(BINARY.exists(), "requires pinned local UCP executable")
    def test_reproduce_pinned_trace(self):
        self.assertEqual(generate(Image(BINARY.read_bytes())), json.loads(OUTPUT.read_text()))

    def test_ledger_keeps_command_disabled(self):
        path = OUTPUT.parent / "ucp306-parity-v1.json"
        models = json.loads(path.read_text())["models"]
        for model in models.values():
            if model["family"] != "VFA":
                continue
            row = next(s for s in model["sites"] if s["site"] == "0x1006b62fc")
            self.assertEqual(row["control"], "test-transmit")
            self.assertTrue(row["offline_edit_disabled"])
            self.assertFalse(row["hardware_write_enabled"])
