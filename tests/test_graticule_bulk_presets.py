import json
from pathlib import Path
import platform
import shutil
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from decimator_net.ucp_fixture import FixtureSession
from tools.ucp_graticule_bulk_check import check

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path("/private/tmp/ucp-dmg-executable")


class BulkPresetTests(unittest.TestCase):
    def test_all_models_exact_buffer_readback_and_restore(self):
        for prefix, (count, _, _) in fleet.VFA.items():
            for baseline, geometry in fleet.VFA_GRATICULE_PRESETS.items():
                raw = bytearray(b"GW" + bytes([0x5a]) * 510)
                raw[0x80:0x80+8*count] = geometry * count
                serial = prefix + "001"
                session = FixtureSession({serial: bytes(raw)})
                for target, expected in fleet.VFA_GRATICULE_PRESETS.items():
                    backend = FixtureBackend(serial, bytes(raw))
                    fleet.set_control(serial, "graticule-all-preset", target, backend=backend)
                    self.assertEqual(fleet.decode_controls(prefix, backend.raw)["graticule-all-preset"], target)
                    self.assertEqual(backend.raw[0x80:0x80+8*count], expected * count)
                    self.assertEqual(backend.raw[:0x80], raw[:0x80])
                    self.assertEqual(backend.raw[0x80+8*count:], raw[0x80+8*count:])
                    self.assertEqual(len(backend.writes), int(target != baseline))
                    if backend.writes:
                        self.assertEqual(backend.writes[0], (0x80, expected * count))
                    fleet.set_control(serial, "graticule-all-preset", baseline, backend=backend)
                    self.assertEqual(backend.raw, raw)
                    session.change(serial, "graticule-all-preset", target)
                    session.change(serial, "graticule-all-preset", baseline)
                    self.assertEqual(session.images[serial], bytes(raw))

    def test_mixed_and_custom_baselines_rejected(self):
        for mixed in (False, True):
            raw = bytearray(b"GW" + bytes(510))
            raw[0x80:0xa0] = fleet.VFA_GRATICULE_PRESETS["anamorphic"] * 4
            raw[0x88:0x90] = (fleet.VFA_GRATICULE_PRESETS["letterbox"] if mixed else bytes(8))
            session = FixtureSession({"MQD001": bytes(raw)})
            row = next(r for r in session.status()["devices"][0]["configuration"]["ucp_controls"]
                       if r["field"] == "graticule-all-preset")
            self.assertFalse(row["editable"])
            with self.assertRaises(ValueError):
                session.change("MQD001", "graticule-all-preset", "pillarbox")
            backend = FixtureBackend("MQD001", bytes(raw))
            with self.assertRaises(ValueError):
                fleet.set_control("MQD001", "graticule-all-preset", "pillarbox", backend=backend)
            self.assertFalse(backend.writes)

    @unittest.skipUnless(BINARY.exists() and platform.system() == "Darwin"
                         and platform.machine() == "arm64" and shutil.which("xcrun"),
                         "requires pinned UCP and Apple Silicon toolchain")
    def test_native_preset_bytes(self):
        evidence = ROOT / "docs/evidence/ucp306-vfa-graticule-bulk-check-v1.json"
        self.assertEqual(check(BINARY), json.loads(evidence.read_text()))
