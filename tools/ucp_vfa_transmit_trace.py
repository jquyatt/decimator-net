"""Record the native UMD test-transmit button and its command write."""
import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import EXECUTABLE_SHA256

OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-vfa-transmit-v1.json"
RANGES = {
    "heading_and_buttons": (0x1006b60c0, 0x1006b6338),
    "callback": (0x1006c925c, 0x1006c934c),
    "meter_pair_constructor": (0x1006b64a0, 0x1006b66c0),
    "meter_pair_callback": (0x1006c9534, 0x1006c9d58),
}


def generate(image):
    return {
        "schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
        "ranges": {key: {"start": hex(start), "end_exclusive": hex(end),
                         "sha256": hashlib.sha256(image.read(start, end-start)).hexdigest()}
                   for key, (start, end) in RANGES.items()},
        "heading": image.literal(0x1008266dc),
        "transmit": {"site": "0x1006b62fc", "callback": "0x1006c925c",
                     "write_call": "0x1006c9324", "tag_range": [0, 15],
                     "address": "0x300 | ((tag >> 3) & 1)",
                     "value": "1 << (tag & 7)", "length": 1,
                     "semantics": "Command byte sent without a read-modify-write. No persistent setting or independent readback established.",
                     "editable": False},
        "meter_pair": {"headings": [image.literal(0x1008267dc), image.literal(0x10082680c)],
                       "sites": ["0x1006b659c", "0x1006b6650"], "callback": "0x1006c9534",
                       "write_call": "0x1006c98f0",
                       "semantics": "For 4 or 16 windows the callback writes a packed range. Other counts use a single register byte. Radio-to-option mapping remains unresolved.",
                       "editable": False},
        "scope": "Static native evidence only. Command and bulk updates remain disabled.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(generate(Image(args.executable.read_bytes())), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("VFA transmit trace is stale")
    else:
        OUTPUT.write_text(result)
