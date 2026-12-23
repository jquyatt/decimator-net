import json
from pathlib import Path
import unittest

from decimator_net import fleet
from tools.ucp_kpa_format_trace import Image
from tools.ucp_vfa_meter_refresh_trace import (
    OUTPUT, generate, load_byte_offset, logical_immediate, lsr_amount,
)

BINARY = Path("/private/tmp/ucp-dmg-executable")


class MeterRefreshTests(unittest.TestCase):
    def test_instruction_decoders(self):
        self.assertEqual(logical_immediate(0x321c0be9), 0x70)
        self.assertEqual(logical_immediate(0x12000508), 3)
        self.assertEqual(logical_immediate(0x12000d08), 15)
        self.assertEqual(lsr_amount(0x53027d29), 2)
        self.assertEqual(lsr_amount(0x53047d08), 4)
        self.assertEqual(load_byte_offset(0x39496108), 0x258)
        for decoder in (logical_immediate, lsr_amount, load_byte_offset):
            with self.assertRaises(ValueError):
                decoder(0)

    @unittest.skipUnless(BINARY.exists(), "requires pinned local UCP executable")
    def test_native_refresh(self):
        self.assertEqual(generate(Image(BINARY.read_bytes())), json.loads(OUTPUT.read_text()))

    def test_every_byte_matches_native_refresh_masks(self):
        paths = json.loads(OUTPUT.read_text())["paths"]
        for prefix in fleet.VFA_AUDIO_METERS:
            count = fleet.VFA[prefix][0]
            packed = count in (4, 16)
            path = paths["packed" if packed else "unpacked"]
            width = path["shift"]
            for byte in range(256):
                raw = bytearray(b"GW" + bytes(510))
                length = count // 2 if packed else count
                raw[0x70:0x70+length] = bytes([byte]) * length
                decoded = fleet.decode_controls(prefix, raw)
                for index in range(count):
                    for side, side_index in (("left", 0), ("right", 1)):
                        shift = (index % 2 * 2 + side_index) * width if packed else side_index * width
                        code = (byte >> shift) & path["low_mask"]
                        maximum = 2 if packed else 4
                        expected = str(code) if code <= maximum else None
                        self.assertEqual(decoded[f"window-{index+1}-meter-{side}"], expected)
                        self.assertEqual(decoded[f"window-{index+1}-meter-{side}-raw"], str(code))
