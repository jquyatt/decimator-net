"""Check native audio routing evidence and offline paired-byte restoration."""
import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from tools.ucp_audio_routing_trace import check
from tools.ucp_kpa_format_trace import Image

ROOT = Path(__file__).resolve().parents[1]
TRACE = json.loads((ROOT / "docs/evidence/ucp306-audio-routing-v1.json").read_text())


class AudioRoutingTests(unittest.TestCase):
    @unittest.skipUnless((ROOT / "UCP 3.0.6 ARM.app/Contents/MacOS/ucp").exists(),
                         "pinned UCP executable is not available")
    def test_native_instructions(self):
        image = Image((ROOT / "UCP 3.0.6 ARM.app/Contents/MacOS/ucp").read_bytes())
        self.assertEqual(check(image), TRACE)

    def test_each_model_paired_nibble_change_read_and_restore(self):
        for prefix in fleet.AUDIO_ROUTING:
            family = "KPA" if prefix in fleet.KPA_FAMILY else "CPA"
            for index, row in enumerate(TRACE["families"][family]):
                output = "sdi" if index < 8 else "hdmi"
                pair = index + 1 if index < 8 else index - 7
                name = f"{output}-audio-pair-{pair}"
                _, address, mask, choices = fleet.fields_for(prefix)[name]
                self.assertEqual((address, mask), (row["register"], row["mask"]))
                raw = bytearray(b"GW" + bytes(510))
                raw[address] = 0x32
                backend = FixtureBackend(prefix + "001", raw)
                baseline = bytes(raw)
                old = fleet.decode_controls(prefix, baseline)[name]
                for value, encoded in choices.items():
                    fleet.set_control(prefix + "001", name, value, backend=backend)
                    expected = bytearray(baseline)
                    expected[address] = (baseline[address] & ~mask) | encoded
                    self.assertEqual(backend.raw, expected)
                    self.assertEqual(fleet.decode_controls(prefix, backend.raw)[name], value)
                    fleet.set_control(prefix + "001", name, old, backend=backend)
                    self.assertEqual(bytes(backend.raw), baseline)
        backend = FixtureBackend("MDA001", b"GW" + bytes(510))
        with self.assertRaises(ValueError):
            fleet.set_control("MDA001", "sdi-audio-pair-1", "off", backend=backend)
        self.assertFalse(backend.writes)
