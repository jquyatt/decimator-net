"""Verify packed VFA meter selectors against the native bitfield instructions."""
import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import EXECUTABLE_SHA256

OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-vfa-meter-pairs-v1.json"


def generate(image):
    def instruction(address):
        return int.from_bytes(image.read(address, 4), "little")

    # BFM with immr > imms is the BFI alias. The other cases use
    # LSL followed by BFXIL to insert the high two bits.
    cases = []
    for parity, side, address, shift_address, expected in (
            (0, "left", 0x1006c9fe0, None, 0),
            (0, "right", 0x1006c9f78, None, 2),
            (1, "left", 0x1006c9fd0, None, 4),
            (1, "right", 0x1006c9f5c, 0x1006c9f58, 6)):
        ins = instruction(address)
        if ins & 0xff800000 != 0x33000000:
            raise ValueError("expected 32-bit BFM")
        immr, imms = (ins >> 16) & 31, (ins >> 10) & 31
        if shift_address is None:
            shift = (-immr) % 32 if immr > imms else 0
            width = imms + 1
        else:
            lsl = instruction(shift_address)
            if lsl & 0xff800000 != 0x53000000:
                raise ValueError("expected 32-bit UBFM")
            shift = (-((lsl >> 16) & 31)) % 32
            if imms + 1 != shift:
                raise ValueError("unexpected preserved low bits")
            width = 8 - shift
        if (shift, width) != (expected, 2):
            raise ValueError("unexpected packed meter field")
        cases.append({"window_parity": parity, "side": side, "shift": shift,
                      "mask": 3 << shift, "instruction": hex(address)})
    code = image.read(0x1006c9ef0, 0x108)
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "range_sha256": hashlib.sha256(code).hexdigest(), "cases": cases,
            "scope": "Static packed selector bitfields for four- and sixteen-window panels. Hardware remains unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(generate(Image(args.executable.read_bytes())), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Meter pair evidence is stale")
    else:
        OUTPUT.write_text(result)
