"""Native converter graticule buffers and exact offline restoration."""
import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from decimator_net.ucp_fixture import control_rows
from tools.ucp_converter_graticule_trace import check
from tools.ucp_kpa_format_trace import Image

ROOT = Path(__file__).resolve().parents[1]
BINARY = ROOT / "UCP 3.0.6 ARM.app/Contents/MacOS/ucp"
TRACE = json.loads((ROOT / "docs/evidence/ucp306-converter-graticule-v1.json").read_text())
INVENTORY = json.loads((ROOT / "docs/evidence/ucp306-control-inventory.json").read_text())


class ConverterGraticuleTests(unittest.TestCase):
    @unittest.skipUnless(BINARY.exists(), "pinned UCP executable unavailable")
    def test_native_constants_and_buffer_order(self):
        self.assertEqual(check(Image(BINARY.read_bytes())), TRACE)

    def test_native_labels_and_blocks_read_change_restore(self):
        ledger = json.loads((ROOT / "docs/evidence/ucp306-parity-v1.json").read_text())["models"]
        for prefix in fleet.CONVERTER_GRATICULES:
            sites = [s for s in ledger[prefix]["sites"] if s["control"] == "graticule-preset"]
            self.assertEqual({s["action_value"] for s in sites}, set(fleet.CONVERTER_GRATICULE_PRESETS))
            for site in sites:
                self.assertEqual(INVENTORY["sites"][site["site"]]["text"],
                                 fleet.CONVERTER_GRATICULE_LABELS[site["action_value"]])
                self.assertEqual(site["field"]["trace"], "ucp306-converter-graticule-v1.json")
            raw = bytearray(b"GW" + bytes([0xa5]) * 510)
            for offset, block in zip((0x51, 0x56), fleet.CONVERTER_GRATICULE_PRESETS["anamorphic"]):
                raw[offset:offset+4] = bytes(block)
            original = bytes(raw)
            backend = FixtureBackend(prefix + "001", raw)
            row = next(r for r in control_rows(prefix, raw) if r["field"] == "graticule-preset")
            self.assertEqual([o["label"] for o in row["options"]], list(fleet.CONVERTER_GRATICULE_LABELS.values()))
            for name, blocks in fleet.CONVERTER_GRATICULE_PRESETS.items():
                fleet.set_control(prefix + "001", "graticule-preset", name, backend=backend)
                expected = bytearray(original)
                for offset, block in zip((0x51, 0x56), blocks):
                    expected[offset:offset+4] = bytes(block)
                self.assertEqual(backend.raw, expected)
                self.assertEqual(fleet.decode_controls(prefix, backend.raw)["graticule-preset"], name)
                fleet.set_control(prefix + "001", "graticule-preset", "anamorphic", backend=backend)
                self.assertEqual(bytes(backend.raw), original)

    def test_custom_baseline_and_wrong_model_are_rejected(self):
        for prefix in ("CPA", "KPA", "LXA"):
            backend = FixtureBackend(prefix + "001", b"GW" + bytes(510))
            with self.assertRaises(ValueError):
                fleet.set_control(prefix + "001", "graticule-preset", "letterbox", backend=backend)
            self.assertFalse(backend.writes)
