"""Check the pinned native converter text write call without executing UCP."""
import argparse
import json
import struct
from pathlib import Path

from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import EXECUTABLE_SHA256

SITES = {
    "CPA family": (0x10069ab74, 0x1006a5848),
    "KPA family": (0x1006d4380, 0x1006e9300),
}
HELPER = 0x10068eec8


def check(image):
    rows = {}
    for family, (constructor, start) in SITES.items():
        words = struct.unpack("<4I", image.read(start, 16))
        # ADD x2,x0,#0x318; ORR w3,wzr,#0xc0; ORR w4,wzr,#0x10; BL.
        if words[:3] != (0x910c6002, 0x321a07e3, 0x321c03e4) or words[3] >> 26 != 0b100101:
            raise ValueError("unexpected converter text instructions")
        displacement = words[3] & 0x3ffffff
        if displacement & (1 << 25):
            displacement -= 1 << 26
        if start + 12 + 4 * displacement != HELPER:
            raise ValueError("unexpected write helper")
        rows[family] = {"constructor": hex(constructor), "instructions": hex(start),
                        "write_call": hex(start + 12)}
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "scope": "Static buffer arguments only. Character conversion and hardware readback unverified.",
            "helper": hex(HELPER), "register": "0xc0", "length": 16,
            "runtime_buffer_offset": "0x318", "families": rows}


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
