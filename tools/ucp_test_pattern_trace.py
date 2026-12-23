"""Recover test pattern selector labels and counts from the pinned UCP constructors."""

import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_converter_menus import stack_literals
from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import EXECUTABLE_SHA256, extract


# The constructor's w4 argument is the highest index, inclusive.
PANELS = {
    "CPA": (0x100697ef0, 0x10069827c, 0x228, 54, 0x1006a0d5c),
    "KPA": (0x1006d06f0, 0x1006d0d4c, 0x620, 58, 0x1006e2418),
    "VFA": (0x1006b2ee8, 0x1006b32e0, 0x4c0, 54, 0x1006c1d60),
}


def build(executable):
    data = executable.read_bytes()
    image = Image(data)
    if int.from_bytes(extract(data, 0x10068b4c0, 4), "little") != 0x11000508:
        raise ValueError("unexpected inclusive menu count")
    panels = {}
    for panel, (start, call, slot, count, handler) in PANELS.items():
        # Verify MOV W4, #last_index and BL to the common menu constructor.
        mov = int.from_bytes(extract(data, call - 4, 4), "little")
        branch = int.from_bytes(extract(data, call, 4), "little")
        target = call + ((((branch & 0x03ffffff) ^ 0x02000000) - 0x02000000) * 4)
        if mov != 0x52800004 | ((count - 1) << 5) or branch >> 26 != 0b100101 or target != 0x10068b410:
            raise ValueError("unexpected native menu call")
        pointers = stack_literals(executable, start, call, slot, count)
        items = [{"index": i, "label": image.literal(pointer), "literal": hex(pointer)}
                 for i, pointer in enumerate(pointers)]
        if any(not item["label"].startswith(f"{i + 1}. ") for i, item in enumerate(items)):
            raise ValueError("unexpected native pattern numbering")
        panels[panel] = {"highest_index": count - 1, "constructor_range": [hex(start), hex(call + 4)],
                         "sha256": hashlib.sha256(extract(data, start, call + 4 - start)).hexdigest(),
                         "call": hex(call), "handler": hex(handler), "items": items}
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "count_helper": {"address": "0x10068b4c0", "instruction": "add w8, w8, #1"},
            "scope": "Native selector labels and counts. Physical signal behavior remains unverified.",
            "panels": panels}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable), indent=2) + "\n"
    if args.check:
        if args.output.read_text() != result:
            raise SystemExit("Test pattern evidence is stale")
    else:
        args.output.write_text(result)
