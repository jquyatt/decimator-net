"""Verify and extract file-backed ARM64 Mach-O code ranges without execution."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

EXECUTABLE_SHA256 = "e8f0e1834360defb9ad6702f333d5f9cddbb9aff21627b702222d2025c7ba900"


def extract(data, address, length):
    if hashlib.sha256(data).hexdigest() != EXECUTABLE_SHA256:
        raise ValueError("unexpected UCP executable hash")
    magic, cpu, _, _, count, size, _, _ = struct.unpack_from("<8I", data)
    if magic != 0xfeedfacf or cpu != 0x100000c or length <= 0:
        raise ValueError("expected a thin ARM64 Mach-O and a positive length")
    pos = 32
    for _ in range(count):
        command, command_size = struct.unpack_from("<II", data, pos)
        if command_size < 8 or pos + command_size > 32 + size:
            raise ValueError("invalid Mach-O load command")
        if command == 0x19:
            vmaddr, _, fileoff, filesize = struct.unpack_from("<4Q", data, pos + 24)
            if vmaddr <= address and address + length <= vmaddr + filesize:
                start = fileoff + address - vmaddr
                if start + length > len(data):
                    raise ValueError("segment exceeds file")
                return data[start:start + length]
        pos += command_size
    raise ValueError("range is not file-backed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("address", type=lambda s: int(s, 0))
    parser.add_argument("length", type=lambda s: int(s, 0))
    args = parser.parse_args()
    chunk = extract(args.executable.read_bytes(), args.address, args.length)
    print(json.dumps({"address": hex(args.address), "length": len(chunk),
                      "sha256": hashlib.sha256(chunk).hexdigest(), "hex": chunk.hex()}, indent=2))
