"""Verify native meter-pair buffer write arguments from the pinned ARM64 image."""
import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import EXECUTABLE_SHA256

OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-vfa-meter-buffer-v1.json"
HELPER = 0x10068eec8


def branch_target(pc, word):
    if word >> 26 != 0b100101:
        raise ValueError("expected BL")
    displacement = word & 0x3ffffff
    if displacement & (1 << 25):
        displacement -= 1 << 26
    return pc + 4 * displacement


def generate(image):
    def word(pc):
        return int.from_bytes(image.read(pc, 4), "little")

    # Both paths pass register 0x70 and a length loaded from stack byte 0x27.
    calls = []
    for pc in (0x1006c98f0, 0x1006c9cdc):
        if (word(pc - 8), word(pc - 4)) != (0x39409fe4, 0x321c0be3):
            raise ValueError("unexpected meter write arguments")
        if branch_target(pc, word(pc)) != HELPER:
            raise ValueError("unexpected meter write helper")
        calls.append({"call": hex(pc), "length_source": "stack[0x27]",
                      "register": "0x70"})
    if word(0x1006c9600) != 0x53017d08 or word(0x1006c9604) != 0x39009fe8:
        raise ValueError("unexpected packed length calculation")
    if word(0x1006c9968) != 0x39009fe8:
        raise ValueError("unexpected unpacked length store")
    individual = 0x1006ca020
    if word(individual - 4) != 0x320003e4 or branch_target(individual, word(individual)) != HELPER:
        raise ValueError("unexpected individual meter write")
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "supersedes": "ucp306-vfa-transmit-v1.json meter_pair.semantics write extent",
            "callback": "0x1006c9534", "helper": hex(HELPER), "calls": calls,
            "individual": {"callback": "0x1006c9df4", "call": hex(individual), "length": 1,
                           "register": "0x70 + window index, or window index / 2 when packed"},
            "packed": {"window_counts": [4, 16], "length": "window_count / 2",
                       "length_shift": "0x1006c9600"},
            "unpacked": {"length": "window_count", "length_store": "0x1006c9968"},
            "callback_sha256": hashlib.sha256(image.read(0x1006c9534, 0x848)).hexdigest(),
            "scope": "Bulk controls write the buffer; individual window controls write one byte. "
                     "Hardware behavior remains unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(generate(Image(args.executable.read_bytes())), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Meter buffer evidence is stale")
    else:
        OUTPUT.write_text(result)
