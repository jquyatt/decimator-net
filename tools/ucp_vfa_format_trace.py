"""Recover the VFA status display from the pinned ARM formatter."""

import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_kpa_format_trace import Image, load_instructions, trace
from tools.ucp_native_slice import EXECUTABLE_SHA256, extract

ENTRY = 0x1006bf2e4
END = 0x1006bf784


def generate(data, image, code):
    # The formatter reads all eight bits of the first byte and bits 0–2
    # of the second. The remaining second-byte bits do not enter its branches.
    strings, indices, rows = [], {}, []
    for high in range(8):
        row = []
        for low in range(256):
            text = trace(image, code, low, high, ENTRY)[0]
            if text not in indices:
                indices[text] = len(strings)
                strings.append(text)
            row.append(indices[text])
        rows.append(row)
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "formatter": hex(ENTRY),
            "code_sha256": hashlib.sha256(extract(data, ENTRY, END - ENTRY)).hexdigest(),
            "scope": "VFA native display text. Index by second byte & 7, then first byte.",
            "strings": strings, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = args.executable.read_bytes()
    image = Image(data)
    code = load_instructions(args.executable, ENTRY, END)
    result = json.dumps(generate(data, image, code), separators=(",", ":")) + "\n"
    if args.check:
        if args.output.read_text() != result:
            raise SystemExit("VFA status format table is stale")
    else:
        with args.output.open("x") as stream:
            stream.write(result)
