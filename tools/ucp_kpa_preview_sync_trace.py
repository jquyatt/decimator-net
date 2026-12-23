"""Recover legacy preview indices and record the native refresh evidence."""

import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_kpa_format_trace import Image, load_instructions, trace
from tools.ucp_native_slice import EXECUTABLE_SHA256


def build(executable):
    image = Image(executable.read_bytes())
    code = load_instructions(executable)
    rows = []
    for high in range(32):
        row = []
        for low in range(256):
            _, locked, aspect = trace(image, code, low, high, legacy=True)
            if locked != bool(high & 0x10):
                raise ValueError("unexpected legacy lock result")
            row.append(aspect)
        rows.append(row)
    return {
        "schema_version": 1,
        "executable_sha256": EXECUTABLE_SHA256,
        "refresh_range": ["0x1006da068", "0x1006da280"],
        "refresh_sha256": hashlib.sha256(image.read(0x1006da068, 0x218)).hexdigest(),
        "checkbox_site": "0x1006d1870",
        "checkbox_refresh": "0x1006da06c",
        "input_formatter_outputs": ["0x1006d92f8", "0x1006d9330"],
        "legacy_index_rows": rows,
        "scope": "Local preview selection only. Rows use status & 31, columns use low byte.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable), separators=(",", ":")) + "\n"
    if args.check:
        if args.output.read_text() != result:
            raise SystemExit("preview sync evidence is stale")
    else:
        args.output.write_text(result)
