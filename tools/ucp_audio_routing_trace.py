"""Check native paired audio routing writes in the pinned UCP executable."""
import argparse
import json
import struct
from pathlib import Path

from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import EXECUTABLE_SHA256

STARTS = {"CPA": 0x1006a1070, "KPA": 0x1006e4b28}
HELPER = 0x10068eec8


def branch_target(pc, word):
    if word >> 26 != 0b100101:
        return None
    offset = word & 0x3ffffff
    if offset & (1 << 25):
        offset -= 1 << 26
    return pc + offset * 4


def register_immediate(word):
    if word & 0xffe0001f == 0x52800003:
        return (word >> 5) & 0xffff
    if word & 0xff8003ff != 0x320003e3:
        return None
    immr, imms = (word >> 16) & 63, (word >> 10) & 63
    length = ((~imms) & 63).bit_length() - 1
    if length < 1:
        return None
    size = 1 << length
    levels = size - 1
    ones = (1 << ((imms & levels) + 1)) - 1
    rotation = immr & levels
    element = ((ones >> rotation) | (ones << (size - rotation))) & ((1 << size) - 1)
    return sum(element << offset for offset in range(0, 32, size))


def check(image):
    families = {}
    for family, start in STARTS.items():
        rows = []
        for index in range(12):
            pc = start + index * 0x130
            words = struct.unpack("<76I", image.read(pc, 0x130))
            calls = [i for i, word in enumerate(words) if branch_target(pc + i * 4, word) == HELPER]
            if len(calls) != 1:
                raise ValueError("unexpected audio write call")
            i = calls[0]
            register = 0x3a + index // 2 if index < 8 else 0x38 + (index - 8) // 2
            shift = 4 * (index % 2)
            # The native handler clamps selections above 8 to Off, merges the
            # adjacent nibble, then sends one byte only when it changed.
            if register_immediate(words[i-2]) != register or words[i-1] != 0x320003e4:
                raise ValueError("unexpected audio register or length")
            merge = 0x12000d08 if shift else 0x121c6d08
            selection = 0x531c6c08 if shift else 0x12000c08
            if merge not in words[:i] or selection not in words[:i] or 0x7100201f not in words[:i]:
                raise ValueError("unexpected audio nibble handling")
            rows.append({"handler": hex(pc), "register": register, "shift": shift,
                         "mask": 15 << shift, "write_call": hex(pc + i * 4)})
        families[family] = rows
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "helper": hex(HELPER), "length": 1, "families": families,
            "scope": "Native changed-byte writes and paired nibble preservation. Hardware unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(check(Image(args.executable.read_bytes())), indent=2) + "\n"
    if args.output:
        args.output.write_text(result)
    else:
        print(result, end="")
