"""Decode the ARM64 meter refresh masks and shifts from the pinned UCP image."""
import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import EXECUTABLE_SHA256

OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-vfa-meter-refresh-v1.json"


def logical_immediate(word):
    """Decode a 32-bit ARM logical immediate, rejecting reserved encodings."""
    if word & 0x7f800000 not in (0x12000000, 0x32000000) or word & (1 << 22):
        raise ValueError("expected 32-bit AND or ORR immediate")
    immr, imms = (word >> 16) & 63, (word >> 10) & 63
    length = ((~imms) & 63).bit_length() - 1
    if length < 1 or length > 5:
        raise ValueError("invalid logical immediate")
    size = 1 << length
    levels = size - 1
    ones = (imms & levels) + 1
    if ones == size:
        raise ValueError("reserved logical immediate")
    value = (1 << ones) - 1
    rotation = immr & levels
    value = ((value >> rotation) | (value << (size - rotation))) & levels_mask(size)
    return sum(value << offset for offset in range(0, 32, size))


def levels_mask(size):
    return (1 << size) - 1


def lsr_amount(word):
    # LSR is the UBFM alias with imms=31 for a 32-bit register.
    if word & 0x7f800000 != 0x53000000 or (word >> 10) & 31 != 31:
        raise ValueError("expected 32-bit LSR")
    return (word >> 16) & 31


def load_byte_offset(word):
    if word & 0xffc00000 != 0x39400000:
        raise ValueError("expected unsigned LDRB")
    return (word >> 10) & 0xfff


def generate(image):
    def word(pc):
        return int.from_bytes(image.read(pc, 4), "little")

    paths = {}
    for name, base, load, mask, shift, expected_mask, expected_shift in (
        ("packed", 0x1006bd67c, 0x1006bd6c4, 0x1006bd6dc, 0x1006bd6ec, 3, 2),
        ("unpacked", 0x1006bd9e0, 0x1006bda10, 0x1006bda14, 0x1006bdb88, 15, 4),
    ):
        register = logical_immediate(word(base))
        offset = load_byte_offset(word(load))
        low_mask = logical_immediate(word(mask))
        amount = lsr_amount(word(shift))
        if (register, offset, low_mask, amount) != (0x70, 0x258, expected_mask, expected_shift):
            raise ValueError("unexpected meter refresh encoding")
        paths[name] = {"register_base": register, "runtime_register_offset": offset,
                       "low_mask": low_mask, "shift": amount,
                       "instructions": [hex(pc) for pc in (base, load, mask, shift)]}
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "routine": "0x1006bbe84", "paths": paths,
            "packed_counts": [4, 16], "scope": "Static refresh bit extraction. "
            "Radio label text and hardware behavior remain unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(generate(Image(args.executable.read_bytes())), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Meter refresh evidence is stale")
    else:
        OUTPUT.write_text(result)
