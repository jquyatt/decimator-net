from pathlib import Path
import unittest

from decimator_net.capture import decode_spi_transfer
from decimator_net.layout import decode_geometry
from tools.ucp_pcap_fixture import validated_waveform
from tools.ucp_synthetic_layout_fixture import synthetic_layout

FIXTURES = Path(__file__).parent / "fixtures"


class DmonWaveformTests(unittest.TestCase):
    def test_public_layout_is_exactly_fabricated(self):
        self.assertEqual((FIXTURES / "synthetic-layout-4windows.bin").read_bytes(),
                         synthetic_layout())

    def test_synthetic_envelopes_reject_mismatched_ids_and_padding(self):
        # Synthetic VirtualHere headers exercise framing without retaining identifiers.
        def message(kind, operation, length):
            data = bytearray(length)
            data[0] = kind
            data[17:21] = operation.to_bytes(4, "little")
            return data

        wire = bytes(8271)
        out = message(18, 1, 46)
        out[33] = 2
        out[42:46] = len(wire).to_bytes(4, "little")
        out.extend(wire)
        ack = message(19, 1, 37)
        ack[33:37] = len(wire).to_bytes(4, "little")
        incoming = message(18, 2, 46)
        incoming[33] = 129
        incoming[42:46] = (65535).to_bytes(4, "little")
        reply = message(19, 2, 37)
        reply[33:37] = (8539).to_bytes(4, "little")
        remaining = 8539
        while remaining:
            size = min(64, remaining)
            reply.extend(bytes([0x31, 0]) + bytes(size - 2))
            remaining -= size
        reply.extend(bytes(65535 - 8539))
        pairs = {1: (out, ack), 2: (incoming, reply)}
        self.assertEqual(validated_waveform(pairs, 1, 2)[0], wire)
        for target, offset in ((ack, 17), (reply, 17), (incoming, 33), (reply, -1)):
            target[offset] ^= 1
            with self.assertRaises(ValueError):
                validated_waveform(pairs, 1, 2)
            target[offset] ^= 1

    def test_synthetic_spi_read_without_capture_or_lz4(self):
        # These pins are generated from a synthetic layout, not a device capture.
        payload = (FIXTURES / "synthetic-layout-4windows.bin").read_bytes()
        command = bytes.fromhex("03 a2 42 00") + bytes(512)
        wire = bytearray(b"\x84\x80")
        for byte in command:
            for bit in range(7, -1, -1):
                level = (byte >> bit & 1) << 4
                wire.extend((0x80 | level, 0x82 | level))
        wire.extend(b"\x80" + b"\x84" * 12)
        response = bytearray(len(wire))
        for index, byte in enumerate(payload):
            for bit in range(8):
                response[67 + 2*(index*8+bit)] = (byte >> (7-bit)) & 1
        self.assertEqual((len(wire), len(response)), (8271, 8271))
        # Independently decode the synthetic header and sampled pin bits.
        header = bytes(sum(((wire[2 + 2*(8*i+j)] >> 4) & 1) << (7-j)
                           for j in range(8)) for i in range(4))
        self.assertEqual(header, bytes.fromhex("03 a2 42 00"))
        independent = bytes(sum((response[67 + 2*(8*i+j)] & 1) << (7-j)
                                for j in range(8)) for i in range(512))
        self.assertEqual(independent, payload)
        self.assertEqual(decode_geometry(payload), [dict(x=x, y=y, width=960, height=540)
                                                    for y in (0, 540) for x in (0, 960)])
        decoded = decode_spi_transfer(wire, response)
        self.assertEqual((decoded["opcode"], decoded["address"], decoded["received"]),
                         (3, 0xa24200, payload))
        for offset in (0, 2, 8259):
            damaged = bytearray(wire)
            damaged[offset] ^= 0x80
            with self.assertRaises(ValueError):
                decode_spi_transfer(damaged, response)
