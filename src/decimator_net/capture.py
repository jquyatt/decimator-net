"""Decode a VirtualHere bulk pair from the observed DMON capture format."""

import argparse
import json
from pathlib import Path

from decimctl.protocol import VFA_Registers
from .fleet import status


FPGA_PREAMBLE = bytes.fromhex("00 40 00 40 48 48 40 00")
FPGA_TRAILER = bytes.fromhex("00 40 48")


def decode_fpga_command(wire):
    """Decode an observed FTDI output waveform into an FPGA command."""
    if not wire.startswith(FPGA_PREAMBLE):
        raise ValueError("invalid FPGA preamble")
    body = wire[len(FPGA_PREAMBLE):]
    trailer = body.endswith(FPGA_TRAILER)
    if trailer:
        body = body[:-len(FPGA_TRAILER)]
    if len(body) < 48 or len(body) % 24:
        raise ValueError("invalid FPGA command length")
    symbols = [body[i:i+3] for i in range(0, len(body), 3)]
    if any(symbol not in (b"\x00@\x00", b"\x08H\x08") for symbol in symbols):
        raise ValueError("invalid FPGA clock symbol")
    command = bytes(sum((symbols[i+j] == b"\x08H\x08") << (7-j)
                        for j in range(8)) for i in range(0, len(symbols), 8))
    header = int.from_bytes(command[:2], "big")
    read = bool(header & 1)
    if read and (trailer or len(command) != 2) or not read and (not trailer or len(command) < 3):
        raise ValueError("invalid FPGA command direction or trailer")
    return {"op": "read-command" if read else "write", "address": header >> 1,
            "payload": command[2:]}


def decode_fpga_read_samples(samples):
    """Decode synchronous FTDI samples after removing USB status bytes."""
    if not samples or len(samples) % 32:
        raise ValueError("incomplete FPGA read samples")
    result = bytearray(len(samples)//32)
    for bit in range(len(samples)//4):
        a, b, c, d = samples[4*bit:4*bit+4]
        if a != b or a & 64 or not c & 64 or c != d:
            raise ValueError(f"unexpected FPGA read clock at bit {bit}")
        result[bit//8] |= ((c >> 3) & 1) << (7-bit%8)
    return bytes(result)


def decode_spi_transfer(wire, response):
    """Decode the observed fixed-size 4-byte-header SPI waveform."""
    if len(wire) != 8271 or len(response) != len(wire) or wire[:2] != b"\x84\x80":
        raise ValueError("invalid SPI transfer length or preamble")
    if wire[8258:] != b"\x80" + b"\x84"*12:
        raise ValueError("invalid SPI trailer")
    if any((value & 0xef) != 0x80 + 2*(index%2)
           for index, value in enumerate(wire[2:8258])):
        raise ValueError("invalid SPI clock")
    if any(wire[index] ^ wire[index+1] != 2 for index in range(2, 8258, 2)):
        raise ValueError("unstable SPI data across clock edge")

    def pack_bits(samples, mask):
        return bytes(sum(bool(samples[i+j] & mask) << (7-j) for j in range(8))
                     for i in range(0, len(samples), 8))

    command = pack_bits(wire[2:8258:2], 16)
    received = pack_bits(response[67:8259:2], 1)
    return {"opcode": command[0], "address": int.from_bytes(command[1:4], "big"),
            "sent": command[4:], "received": received}


def decode_bulk(request, reply):
    if len(request) < 46 or len(reply) < 37 or request[0] != 18 or reply[0] != 19:
        raise ValueError("invalid VirtualHere message")
    count = int.from_bytes(request[42:46], "little")
    length = int.from_bytes(reply[33:37], "little")
    if count != 16384 or request[46:] != bytes.fromhex("00 40 40 00") * 4096:
        raise ValueError("expected 512-byte read clock")
    if length != 16914 or len(reply) < 37 + length:
        raise ValueError("invalid FTDI response length")
    payload = reply[37:37 + length]
    samples = bytearray()
    for i in range(0, length, 64):
        packet = payload[i:i + 64]
        if packet[:2] not in (b"\x31\x00", b"\x31\x60"):
            raise ValueError(f"unexpected FTDI status at {i}")
        samples.extend(packet[2:])
    result = decode_fpga_read_samples(samples)
    if result[:2] != b"GW":
        raise ValueError("expected GW register block")
    return bytes(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("reply", type=Path)
    args = parser.parse_args()
    raw = decode_bulk(args.request.read_bytes(), args.reply.read_bytes())
    print(json.dumps(status(VFA_Registers.from_buffer_copy(raw)), indent=2))


if __name__ == "__main__":
    main()
