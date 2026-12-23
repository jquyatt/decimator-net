import json
from pathlib import Path
import platform
import shutil
import unittest

from decimator_net.converter_preview_sync import output_index, synchronized_indices
from decimator_net.ucp_fixture import FixtureSession
from tools.ucp_kpa_preview_sync_check import check
from tools.ucp_kpa_preview_sync_trace import build

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path("/private/tmp/ucp-dmg-executable")
NATIVE = BINARY.exists() and platform.system() == "Darwin" and platform.machine() == "arm64" and shutil.which("xcrun")


class PreviewSyncTests(unittest.TestCase):
    def test_output_dispatch_boundaries(self):
        cases = {0: 2, 1: 5, 2: 2, 3: 5, 4: 6, 11: 6, 12: 7, 24: 7,
                 25: 8, 34: 8, 35: 7, 37: 7, 38: 8, 40: 8, 41: 9,
                 45: 9, 46: 10, 50: 10, 51: 9, 53: 9, 54: 10, 56: 10, 57: 0, 63: 0}
        for code, expected in cases.items():
            self.assertEqual(output_index(code, 2), expected, code)

    def test_source_lock_toggle_and_restore(self):
        raw = bytearray(b"GW" + bytes(510))
        raw[0x10:0x14] = bytes.fromhex("01 40 ee 58")
        raw[0x22], raw[0x23], raw[0x24] = 4, 2, 1
        serial = "KPA001"
        session = FixtureSession({serial: bytes(raw)})
        session.change(serial, "aspect-preview", "1")

        def selections():
            return tuple(session.converter_previews[serial].values())

        self.assertEqual(selections(), ("5", "6"))
        session.change(serial, "scaler-source", "hdmi")
        self.assertEqual(selections(), ("7", "6"))
        session.change(serial, "scaler-source", "sdi")
        self.assertEqual(selections(), ("5", "6"))
        self.assertEqual(session.images[serial], bytes(raw))
        session.change(serial, "aspect-preview", "0")
        session.change(serial, "output-mode-preview-input", "8")
        session.change(serial, "scaler-source", "hdmi")
        self.assertEqual(selections(), ("8", "6"))
        session.change(serial, "scaler-source", "sdi")
        with self.assertRaises(ValueError):
            session.change(serial, "aspect-preview", "true")

    def test_legacy_lock_and_unavailable_source(self):
        raw = bytearray(b"GW" + bytes(510))
        raw[0x10:0x12] = bytes.fromhex("01 10")
        raw[0x23] = 1
        self.assertEqual(synchronized_indices("CLD", raw), (4, 0, False))
        raw[0x33] = 1
        self.assertEqual(synchronized_indices("CLD", raw), (33, 0, True))
        with self.assertRaises(ValueError):
            FixtureSession({"MQD001": bytes(raw)}).change("MQD001", "aspect-preview", "1")

    @unittest.skipUnless(NATIVE, "requires pinned UCP and Apple Silicon toolchain")
    def test_native_reproduction(self):
        package = ROOT / "src/decimator_net/kpa_preview_sync.json"
        expected = json.dumps(build(BINARY), separators=(",", ":")) + "\n"
        self.assertEqual(package.read_text(), expected)
        evidence = ROOT / "docs/evidence/ucp306-kpa-preview-sync-check-v1.json"
        self.assertEqual(check(BINARY), json.loads(evidence.read_text()))
