"""Check the native Size header and aligned UMD and Status size selectors."""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from tools.ucp_native_slice import EXECUTABLE_SHA256, extract

OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-layout-size-headers-v1.json"


def build(data):
    def word(address):
        return int.from_bytes(extract(data, address, 4), "little")

    # Size is constructed at x=146, loaded from the same stack slot as both
    # combo boxes. The section association follows their native tab placement.
    expected = {0x1006b4d00: 0xd0000b88, 0x1006b4d04: 0x91048108,
                0x1006b4d08: 0x91003113, 0x1006b4d14: 0xaa1303e2,
                0x1006b4d18: 0xbd415be0, 0x1006b4608: 0xbd4ae520,
                0x1006b460c: 0xbd015be0,
                0x1006b4d1c: 0x97ff56da, 0x1006b4ef0: 0xbd415be0,
                0x1006b4ef8: 0x97ff5946, 0x1006b5198: 0xbd415be0,
                0x1006b51a0: 0x97ff589c}
    if any(word(address) != value for address, value in expected.items()):
        raise ValueError("native Size header or selector placement changed")
    if struct.unpack("<f", extract(data, 0x100823ae4, 4))[0] != 146:
        raise ValueError("unexpected Size column position")
    raw = extract(data, 0x100826120, 32)
    length = int.from_bytes(raw[8:12], "little")
    label = raw[12:12+2*length].decode("utf-16le")
    if label != "Size":
        raise ValueError("unexpected native Size heading")
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "header": {"label": label, "literal": "0x100826120", "constructor_call": "0x1006b4d1c",
                       "x": 146},
            "selectors": [
                {"section": section, "field": field, "site": hex(site), "x_load": hex(load),
                 "stored_field": stored, "handler": "0x1006c85e4",
                 "menu_trace": "ucp306-layout-selectors-unlabeled-v1.json",
                 "options": ["8", "16", "32"]}
                for section, field, site, load, stored in (
                    ("UMDs", "umd-size", 0x1006b4ef8, 0x1006b4ef0, "window-24"),
                    ("Status", "status-size", 0x1006b51a0, 0x1006b5198, "window-30"))],
            "code_sha256": hashlib.sha256(extract(data, 0x1006b4d00, 0x4a4)).hexdigest(),
            "scope": "Size is the literal column heading. Section association follows native widget placement. "
                     "Options are native labels. Physical units and behavior remain unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable.read_bytes()), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Size header evidence is stale")
    else:
        OUTPUT.write_text(result)
