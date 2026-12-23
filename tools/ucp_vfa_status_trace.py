"""Record the VFA read-only format display refresh and formatter."""
import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import EXECUTABLE_SHA256

OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-vfa-status-v1.json"
RANGES = {"constructor": (0x1006b26b0, 0x1006b2874),
          "refresh": (0x1006bc52c, 0x1006bc5cc),
          "formatter": (0x1006bf2e4, 0x1006bf75c)}


def generate(image):
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "ranges": {k: {"start": hex(a), "end_exclusive": hex(b),
                           "sha256": hashlib.sha256(image.read(a, b-a)).hexdigest()}
                       for k, (a, b) in RANGES.items()},
            "site": "0x1006b27ec", "refresh": "0x1006bc598",
            "formatter": "0x1006bf2e4", "first_offset": 0x10, "stride": 2,
            "count": "panel window count at offset 0x4c",
            "scope": "Refresh passes two bytes to the native display formatter. The fixture exposes raw bytes only. Display text and hardware behavior remain unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(generate(Image(args.executable.read_bytes())), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("VFA status trace is stale")
    else:
        OUTPUT.write_text(result)
