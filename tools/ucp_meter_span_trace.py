"""Verify native meter span encoding and its layout normalization."""
import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_native_slice import EXECUTABLE_SHA256, extract

OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-meter-span-v1.json"


def build(data):
    expected = {
        0x1006b130c: 0xb940556b,  # load vertical position
        0x1006b1334: 0x3941656b,  # load stored span index
        0x1006b1358: 0x1b09256b,  # index * 50 + 50
        0x1006b13d0: 0xb94027ea,  # load vertical position
        0x1006b13d4: 0xb94017eb,  # load span
        0x1006b13f0: 0x4b0b014a,  # frame height minus span
        0x1006c09b0: 0x39416501,  # refresh index
        0x1006c09c0: 0x11000508,  # display index + 1
        0x1006c8a44: 0x97ffa1f6,  # call layout validator
    }
    for address, word in expected.items():
        if int.from_bytes(extract(data, address, 4), "little") != word:
            raise ValueError(f"unexpected meter span instruction at {address:#x}")
    code = extract(data, 0x1006b121c, 0x26c)
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "validator": "0x1006b121c", "validator_sha256": hashlib.sha256(code).hexdigest(),
            "position": {"stored_field": "window-54", "site": "0x1006b5844"},
            "span": {"stored_field": "window-59", "site": "0x1006b5998",
                     "refresh_load": "0x1006c09b0", "handler": "0x1006c895c",
                     "menu": [{"code": i, "label": str(50 * (i + 1))} for i in range(16)]},
            "scope": "Native validation uses (index + 1) * 50 for the vertical span. "
                     "Position and span names are inferred from geometry. Physical units remain unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable.read_bytes()), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Meter span evidence is stale")
    else:
        OUTPUT.write_text(result)
