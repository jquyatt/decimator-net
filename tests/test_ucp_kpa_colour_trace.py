"""Compare native colour evidence with offline read/change/restore behavior."""
import json
from pathlib import Path
import unittest
import sys

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from tools.ucp_kpa_colour_trace import HANDLERS
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from ucp_parity_report import KPA_HANDLERS, KPA_READ_MASKS

TRACE = json.loads((Path(__file__).resolve().parents[1] /
                    "docs/evidence/ucp306-kpa-colour-handlers-v1.json").read_text())


class ColourTraceTests(unittest.TestCase):
    def test_native_fields_match_inventory_and_fixture(self):
        self.assertEqual(set(TRACE["handlers"]), set(HANDLERS))
        for name, (entry, address, mask) in HANDLERS.items():
            native = TRACE["handlers"][name]
            self.assertEqual(native["handler"], hex(0x100000000 + entry))
            self.assertEqual(KPA_HANDLERS[f"{entry:x}"], name)
            self.assertEqual((native["address"], native["mask"]), (address, mask))
            self.assertEqual(KPA_READ_MASKS[name], (address, mask))
            for prefix in fleet.KPA_FAMILY:
                _, addr, field_mask, choices = fleet.fields_for(prefix)[name]
                self.assertEqual((addr, field_mask), (address, mask))
                for original in range(256):
                    raw = bytearray(b"GW" + bytes(510))
                    raw[address] = original
                    # Reserved selector codes are intentionally not writable.
                    if original & mask not in choices.values():
                        continue
                    baseline = bytes(raw)
                    backend = FixtureBackend(prefix + "001", baseline)
                    previous = fleet.decode_controls(prefix, baseline)[name]
                    for value, code in choices.items():
                        fleet.set_control(prefix + "001", name, value, backend=backend)
                        expected = bytearray(baseline)
                        expected[address] = (original & ~mask) | code
                        self.assertEqual(backend.raw, expected)
                        self.assertEqual(fleet.decode_controls(prefix, backend.raw)[name], value)
                        fleet.set_control(prefix + "001", name, previous, backend=backend)
                        self.assertEqual(bytes(backend.raw), baseline)

    def test_other_model_rejected(self):
        backend = FixtureBackend("MDA001", b"GW" + bytes(510))
        for name in HANDLERS:
            with self.assertRaises(ValueError):
                fleet.set_control("MDA001", name, "on", backend=backend)
        self.assertFalse(backend.writes)
