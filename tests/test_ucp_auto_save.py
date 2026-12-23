import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from decimator_net.ucp_fixture import FixtureSession
from tools.ucp_auto_save_trace import build, OUTPUT

BINARY = Path("/private/tmp/ucp-dmg-executable")


class AutoSaveTests(unittest.TestCase):
    def test_read_only_feedback_and_model_gates(self):
        for prefix in fleet.MODELS:
            serial = prefix + "001"
            raw = bytearray(b"GW" + bytes(510))
            address = fleet.AUTO_SAVE_REGISTERS.get(prefix)
            if address is not None:
                for byte in range(256):
                    raw[address] = byte
                    expected = "on" if byte & 1 else "off"
                    self.assertEqual(fleet.decode_controls(prefix, raw)["auto-save"], expected)
                session = FixtureSession({serial: bytes(raw)})
                row = next(r for r in session.status()["devices"][0]["configuration"]["ucp_controls"]
                           if r["field"] == "auto-save")
                self.assertEqual(row["value"], "on")
                self.assertFalse(row["editable"])
                with self.assertRaises(ValueError):
                    session.change(serial, "auto-save", "off")
            else:
                self.assertNotIn("auto-save", fleet.decode_controls(prefix, raw))
            backend = FixtureBackend(serial, bytes(raw))
            with self.assertRaises(ValueError):
                fleet.set_control(serial, "auto-save", "on", backend=backend)
            self.assertEqual(backend.writes, [])

    @unittest.skipUnless(BINARY.exists(), "requires pinned UCP executable")
    def test_native_evidence(self):
        self.assertEqual(build(BINARY.read_bytes()), json.loads(OUTPUT.read_text()))
