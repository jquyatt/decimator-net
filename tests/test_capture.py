import unittest
from decimator_net.capture import (
    FPGA_PREAMBLE, FPGA_TRAILER, decode_bulk, decode_fpga_command, decode_fpga_read_samples,
    decode_spi_transfer,
)


class CaptureTest(unittest.TestCase):
    def test_fpga_commands(self):
        def waveform(command):
            return b"".join(b"\x08H\x08" if byte & (1 << bit) else b"\0@\0"
                            for byte in command for bit in reversed(range(8)))

        read = FPGA_PREAMBLE + waveform(((0x57 << 1) | 1).to_bytes(2, "big"))
        self.assertEqual(decode_fpga_command(read),
                         {"op": "read-command", "address": 0x57, "payload": b""})
        write = FPGA_PREAMBLE + waveform((0x80 << 1).to_bytes(2, "big") + b"\x10\x20") + FPGA_TRAILER
        self.assertEqual(decode_fpga_command(write),
                         {"op": "write", "address": 0x80, "payload": b"\x10\x20"})
        for invalid in (read + FPGA_TRAILER, write[:-3], read[:-1], b"bad" + read,
                        read[:9] + b"!" + read[10:]):
            with self.assertRaises(ValueError):
                decode_fpga_command(invalid)

    def test_fpga_read_sample_validation(self):
        samples = b"".join(b"??\x7f\x7f" if 0xa5 & (1 << bit) else b"??ww"
                           for bit in reversed(range(8)))
        self.assertEqual(decode_fpga_read_samples(samples), b"\xa5")
        for invalid in (samples[:-1], b"!" + samples[1:], samples[:2] + b"\0" + samples[3:]):
            with self.assertRaises(ValueError):
                decode_fpga_read_samples(invalid)

    def test_spi_transfer(self):
        command = bytes.fromhex("03 a2 42 00") + bytes(range(256))*2
        wire = bytearray(b"\x84\x80")
        for byte in command:
            for bit in reversed(range(8)):
                data = 16 if byte & (1 << bit) else 0
                wire.extend((0x80 | data, 0x82 | data))
        wire.extend(bytes([0x80]) + bytes([0x84])*12)
        response = bytearray(len(wire))
        expected = bytes(range(256))*2
        for bit in range(4096):
            response[67+2*bit] = (expected[bit//8] >> (7-bit%8)) & 1
        decoded = decode_spi_transfer(wire, response)
        self.assertEqual((decoded["opcode"], decoded["address"]), (3, 0xa24200))
        self.assertEqual(decoded["sent"], command[4:])
        self.assertEqual(decoded["received"], expected)
        for offset, message in ((3, "unstable SPI data"), (8258, "SPI trailer")):
            damaged = bytearray(wire)
            damaged[offset] ^= 0x10
            with self.assertRaisesRegex(ValueError, message):
                decode_spi_transfer(damaged, response)
        wire[4] ^= 1
        with self.assertRaisesRegex(ValueError, "clock"):
            decode_spi_transfer(wire, response)

    def test_bulk_pair(self):
        request = bytearray(46)
        request[0] = 18
        request[42:46] = (16384).to_bytes(4, 'little')
        request.extend(bytes.fromhex('00 40 40 00') * 4096)
        reply = bytearray(37)
        reply[0] = 19
        reply[33:37] = (16914).to_bytes(4, 'little')
        snapshot = b'GW' + bytes(range(255)) * 2
        samples = b''.join(b'??\x7f\x7f' if byte & (1 << bit) else b'??ww'
                           for byte in snapshot for bit in reversed(range(8)))
        for i in range(0, len(samples), 62):
            reply.extend(b'1\x60' if i else b'1\x00')
            reply.extend(samples[i:i+62])
        self.assertEqual(decode_bulk(request, reply), snapshot)
        with self.assertRaises(ValueError):
            decode_bulk(request, reply[:-1])
        reply[42] ^= 8
        with self.assertRaises(ValueError):
            decode_bulk(request, reply)
