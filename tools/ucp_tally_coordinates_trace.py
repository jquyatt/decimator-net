"""Check native Tallies X/Y headings, input bounds, refresh and commit sites."""
import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import EXECUTABLE_SHA256

OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-tally-coordinates-v1.json"
WORDS = {
    0x1006b4578: 0x913ee908, 0x1006b4580: 0x91003117,
    0x1006b45b8: 0x913f2908, 0x1006b45c4: 0x91003115,
    0x1006b4d04: 0x91048108, 0x1006b4d08: 0x91003113,
    0x1006b5234: 0xaa1703e2, 0x1006b5264: 0xaa1503e2, 0x1006b5298: 0xaa1303e2,
    0x1006b5330: 0x2a1f03e2, 0x1006b5338: 0x52800c83,
    0x1006b53a4: 0x2a1f03e2, 0x1006b53ac: 0x52800c83,
    0x1006c06c4: 0xb9403500, 0x1006c0734: 0xb9403900,
    0x1006bfac0: 0xb9003900, 0x1006bfa40: 0xb9002d00,
}


def build(data):
    image = Image(data)
    for pc, expected in WORDS.items():
        if int.from_bytes(image.read(pc, 4), "little") != expected:
            raise ValueError(f"unexpected native tally coordinate instruction at {pc:x}")
    headings = [image.literal(a) for a in (0x100825fc6, 0x100825fd6, 0x10082612c)]
    if headings != ["X", "Y", "Size"]:
        raise ValueError("unexpected native tally headings")
    ranges = [(0x1006b5234, 0x1006b5430), (0x1006c0694, 0x1006c0754),
              (0x1006bfa00, 0x1006bfac4)]
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "headings": headings, "stored_range": [0, 2047], "constructor_numeric_parameters": [0, 100, 0],
            "fields": {
                "tally-x": {"site": "0x1006b5344", "runtime_offset": 0x34,
                            "refresh": "0x1006c06c4", "commit": "0x1006bfa40"},
                "tally-y": {"site": "0x1006b53b8", "runtime_offset": 0x38,
                            "refresh": "0x1006c0734", "commit": "0x1006bfac0"}},
            "ranges": [{"start": hex(a), "end_exclusive": hex(b),
                        "sha256": hashlib.sha256(image.read(a, b-a)).hexdigest()}
                       for a, b in ranges],
            "scope": "Static numeric UI and runtime fields. Serialized widths are 11 bits. Hardware unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable.read_bytes()), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Tally coordinates evidence is stale")
    else:
        OUTPUT.write_text(result)
