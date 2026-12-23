"""Record the pinned ARM instructions for the Tallies size display conversion."""
import argparse
import hashlib
import json
from pathlib import Path

from ucp_native_slice import EXECUTABLE_SHA256, extract

RANGES = {"constructor": (0x1006b5418, 0x18), "refresh": (0x1006c0754, 0x38),
          "commit": (0x1006bfac4, 0x30)}
OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-tally-size-trace.json"


def build(data):
    ranges = {}
    for name, (address, length) in RANGES.items():
        code = extract(data, address, length)
        ranges[name] = {"address": hex(address), "length": length,
                        "sha256": hashlib.sha256(code).hexdigest(), "hex": code.hex()}
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256, "ranges": ranges,
            "semantics": {"stored_bits": 6, "display_range": [1, 64],
                          "refresh": "0x1006c0774 loads byte; 0x1006c077c adds 1",
                          "commit": "0x1006bfad8 rounds UI value; 0x1006bfae4 subtracts 1; 0x1006bfaf0 stores byte",
                          "scope": "Static UI and layout buffer conversion. Hardware rendering unverified."}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable.read_bytes()), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Tally size trace is stale")
    else:
        OUTPUT.write_text(result)
