import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from tools.ucp_converter_format_write_trace import PATHS, build, projection

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/evidence/ucp306-converter-format-write-v1.json"
BINARY = Path("/private/tmp/ucp-dmg-executable")


class ConverterFormatWriteTests(unittest.TestCase):
    def test_stock_masked_comparison_and_full_byte_projection(self):
        for family, path in PATHS.items():
            mask = path["mask"]
            for old in range(256):
                for selected in range(mask + 1):
                    expected = None if old & mask == selected else selected
                    self.assertEqual(projection(family, old, selected), expected)
                    self.assertEqual(projection(family, old, selected | (255 ^ mask)), expected)

    def test_fixture_preserves_adjacent_bits_and_restores(self):
        for prefix in sorted(fleet.SCALERS):
            _, address, mask, choices = fleet.fields_for(prefix)["converter-format"]
            family = "KPA" if prefix in fleet.KPA_FAMILY else "CPA"
            self.assertEqual(mask, PATHS[family]["mask"])
            for upper in range(256):
                raw = bytearray(b"GW" + bytes(510))
                raw[address] = (upper & ~mask) | choices["0"]
                original = bytes(raw)
                backend = FixtureBackend(prefix + "001", original)
                fleet.set_control(prefix + "001", "converter-format", "1", backend=backend)
                self.assertEqual(backend.raw[address], (original[address] & ~mask) | choices["1"])
                self.assertEqual(fleet.decode_controls(prefix, backend.raw)["converter-format"], "1")
                self.assertEqual(bytes(backend.raw[:address]), original[:address])
                self.assertEqual(bytes(backend.raw[address+1:]), original[address+1:])
                fleet.set_control(prefix + "001", "converter-format", "0", backend=backend)
                self.assertEqual(bytes(backend.raw), original)

    @unittest.skipUnless(BINARY.exists(), "requires pinned UCP executable")
    def test_pinned_native_write_trace(self):
        self.assertEqual(build(BINARY.read_bytes()), json.loads(EVIDENCE.read_text()))
