"""Compare CPA and KPA legacy status formatters in the pinned executable."""

import argparse
import hashlib
import json
from pathlib import Path
import struct

from tools.ucp_kpa_format_trace import END, Image, load_instructions, trace
from tools.ucp_native_slice import EXECUTABLE_SHA256

CPA_ENTRY, CPA_END = 0x10069ed80, 0x10069f220
KPA_ENTRY = 0x1006dc250


def generate(image, code):
    strings, indices, rows = [], {}, []
    for high in range(32):
        row = []
        for low in range(256):
            value = trace(image, code, low, high, legacy=True)[0].strip()
            if value not in indices:
                indices[value] = len(strings)
                strings.append(value)
            row.append(indices[value])
        rows.append(row)
    base = 0x1006d8f94 + 12856
    targets = [base + struct.unpack("<i", image.read(base + 4*i, 4))[0] for i in range(8)]
    if targets[5:] != [0x1006d8fa8] * 3:
        raise ValueError("unexpected KPA legacy model dispatch")
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "formatter": hex(KPA_ENTRY), "legacy_flag": "panel + 0x1c",
            "legacy_variants": [5, 6, 7],
            "scope": "Stock legacy display, indexed by high byte & 31 then low byte. Trailing whitespace removed.",
            "strings": strings, "rows": rows}


def compare_cpa(image, code):
    from decimator_net.fleet import vfa_native_format
    for high in range(8):
        for low in range(256):
            if trace(image, code, low, high, CPA_ENTRY)[0] != vfa_native_format(low, high):
                raise ValueError(f"CPA/VFA native formatter mismatch at {low:x}/{high:x}")
    return {"formatter": hex(CPA_ENTRY), "compared_to": "vfa_formats.json",
            "cases": 2048, "differences": 0}


def evidence(image, table, cpa_comparison):
    encoded = (json.dumps(table, separators=(",", ":")) + "\n").encode()
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "kpa_trace_range": [hex(KPA_ENTRY), hex(END)],
            "kpa_trace_range_sha256": hashlib.sha256(image.read(KPA_ENTRY, END - KPA_ENTRY)).hexdigest(),
            "cpa_range": [hex(CPA_ENTRY), hex(CPA_END)],
            "cpa_range_sha256": hashlib.sha256(image.read(CPA_ENTRY, CPA_END - CPA_ENTRY)).hexdigest(),
            "legacy_variants": [5, 6, 7], "legacy_prefixes": ["CLD", "CLE", "CLF"],
            "legacy_flag": "panel + 0x1c", "legacy_cases": 8192,
            "legacy_table_sha256": hashlib.sha256(encoded).hexdigest(),
            "cpa_comparison": cpa_comparison,
            "refresh": {"legacy": ["0x1006d92f8", "0x1006d9330"],
                        "cpa": ["0x10069c8bc", "0x10069c8ec"]},
            "scope": "Static ARM formatter evaluation. Physical output and firmware gates remain unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    image = Image(args.executable.read_bytes())
    code = load_instructions(args.executable)
    table = generate(image, code)
    result = json.dumps(table, separators=(",", ":")) + "\n"
    comparison = compare_cpa(image, load_instructions(args.executable, CPA_ENTRY, CPA_END))
    report = json.dumps(evidence(image, table, comparison), indent=2) + "\n"
    if args.check:
        if args.output.read_text() != result:
            raise SystemExit("legacy converter format table is stale")
        if args.evidence and args.evidence.read_text() != report:
            raise SystemExit("converter status evidence is stale")
    else:
        with args.output.open("x") as stream:
            stream.write(result)
        if args.evidence:
            with args.evidence.open("x") as stream:
                stream.write(report)
    print(json.dumps(comparison))
