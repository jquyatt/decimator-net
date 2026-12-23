import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from tools.ucp_kpa_format_trace import Image
from tools.ucp_vfa_meter_pairs_trace import OUTPUT, generate

BINARY = Path("/private/tmp/ucp-dmg-executable")


class PackedMeterPairTests(unittest.TestCase):
    def test_native_instruction_evidence(self):
        cases = json.loads(OUTPUT.read_text())["cases"]
        self.assertEqual([(c["window_parity"], c["side"], c["mask"]) for c in cases],
                         [(0, "left", 0x03), (0, "right", 0x0c),
                          (1, "left", 0x30), (1, "right", 0xc0)])

    @unittest.skipUnless(BINARY.exists(), "requires pinned local UCP executable")
    def test_reproduce_native_instructions(self):
        self.assertEqual(generate(Image(BINARY.read_bytes())), json.loads(OUTPUT.read_text()))

    def test_packed_fields_preserve_all_other_bits_and_restore(self):
        for prefix in ("MQC", "MQD", "VPA", "VPB"):
            for index, side, mask, value_bits in ((0, "left", 0x03, 2),
                                                 (0, "right", 0x0c, 8),
                                                 (1, "left", 0x30, 32),
                                                 (1, "right", 0xc0, 128)):
                raw = bytearray(b"GW" + bytes(510))
                raw[0x70] = 0x55
                before = bytes(raw)
                backend = FixtureBackend(prefix + "001", before)
                field = f"window-{index+1}-meter-{side}"
                fleet.set_control(prefix + "001", field, "2", backend=backend)
                self.assertEqual(backend.raw[0x70], (0x55 & ~mask) | value_bits)
                self.assertEqual(fleet.decode_controls(prefix, backend.raw)[field], "2")
                fleet.set_control(prefix + "001", field, "1", backend=backend)
                self.assertEqual(bytes(backend.raw), before)
