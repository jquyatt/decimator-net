"""Verify the stock tally refresh projection without executing UCP."""
import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_native_slice import EXECUTABLE_SHA256, extract

START, END = 0x1006bd16c, 0x1006bd1a8
OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-tally-refresh-v1.json"


def build(image):
    code = extract(image, START, END - START)
    words = {START + i: int.from_bytes(code[i:i+4], "little") for i in range(0, len(code), 4)}
    # Load cached register byte, AND with one, compare to current selection,
    # and pass the masked value to the same control used by the writer.
    expected = {0x1006bd174: 0x394abd08, 0x1006bd17c: 0x12000108,
                0x1006bd184: 0xf941e920, 0x1006bd190: 0x6b08001f,
                0x1006bd19c: 0xf941e900, 0x1006bd1a0: 0xb85543a1}
    if any(words[pc] != word for pc, word in expected.items()):
        raise ValueError("unexpected native tally refresh instructions")
    writer = extract(image, 0x1006c2bac, 4)
    if int.from_bytes(writer, "little") != 0x390abd09:
        raise ValueError("unexpected native tally cache store")
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "range": [hex(START), hex(END)], "code_sha256": hashlib.sha256(code).hexdigest(),
            "cached_byte_offset": 0x2af, "register_address": 0x57,
            "refresh_mask": 1, "control_pointer_offset": 0x3d0,
            "writer_cache_store": "0x1006c2bac",
            "scope": "Stock selection projection when refresh is visible and idle. Write mask is model dependent. Physical behavior unverified.",
            "cases": [{"register_low_two_bits": value, "stock_selection": value & 1}
                      for value in range(4)]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable.read_bytes()), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Tally refresh evidence is stale")
    else:
        OUTPUT.write_text(result)
