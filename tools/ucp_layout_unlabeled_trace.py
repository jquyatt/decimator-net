"""Trace layout widgets, their column headings and stored fields."""
import argparse
import hashlib
import json
from pathlib import Path

from ucp_native_slice import EXECUTABLE_SHA256, extract

OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-layout-unlabeled-trace.json"
WIDGETS = ((0x6b575c, 0x4c, 11), (0x6b57d0, 0x50, 11),
           (0x6b5844, 0x54, 11), (0x6b58b8, 0x58, 5))
LABELS = {0x6b575c: ("Left X", 0x100826190, 24),
          0x6b57d0: ("Right X", 0x1008261b0, 85),
          0x6b58b8: ("Bar Width", 0x1008261d0, 207)}


def build(data):
    for label, address, _ in LABELS.values():
        raw = extract(data, address, 64)
        length = int.from_bytes(raw[8:12], "little")
        if raw[12:12 + 2 * length].decode("utf-16le") != label:
            raise ValueError("unexpected native column heading")
    ranges = {}
    for name, address, length in (("constructors", 0x1006b56f0, 0x2ac),
                                  ("commit", 0x1006bfaf4, 0xf0),
                                  ("refresh", 0x1006c07cc, 0x214),
                                  ("validation", 0x1006b121c, 0x26c),
                                  ("column_headers", 0x1006b54d4, 0xfc)):
        code = extract(data, address, length)
        ranges[name] = {"address": hex(address), "length": length,
                        "sha256": hashlib.sha256(code).hexdigest()}
    widgets = [{"site": hex(2**32 + pc), "runtime_offset": hex(offset),
                "four_bit": hex(bit), "other_bit": hex(bit + 0x2d),
                "width": width, "display_add": int(width == 5),
                "label": LABELS.get(pc, (None, None, None))[0],
                "header_address": hex(LABELS[pc][1]) if pc in LABELS else None,
                "column_x": LABELS.get(pc, (None, None, None))[2]}
               for (pc, offset, width), bit in zip(WIDGETS, (0x227, 0x232, 0x23d, 0x248))]
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "ranges": ranges, "widgets": widgets,
            "scope": "Column headings align with three named widgets. The fourth widget remains "
                     "unidentified. Native validation uses the fourth code and bar width to "
                     "adjust X positions and the third coordinate to the frame height. "
                     "Hardware meaning remains unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable.read_bytes()), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Unlabeled layout trace is stale")
    else:
        OUTPUT.write_text(result)
