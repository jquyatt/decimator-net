"""Verify the separate decimctl EEPROM name reader and UCP text callback evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

from tools.ucp_native_slice import EXECUTABLE_SHA256, extract

SOURCE_SHA256 = "2d7e7164f98f0283847b7db8bd86ff7545c9bd1c7bb4baad8f1a06c50af72f15"
OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-identity-reader-v1.json"


def build(executable, wheel):
    with zipfile.ZipFile(wheel) as archive:
        source = archive.read("decimctl/__init__.py")
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("unexpected decimctl reader source")
    if b"create_string_buffer(eeprom[92:92+16]).value" not in source:
        raise ValueError("missing decimctl name reader")
    data = executable.read_bytes()
    regions = {}
    for name, address, length in (("refresh", 0x1006d9024, 0x2c),
                                  ("commit", 0x1006e0cec, 0x18),
                                  ("writer", 0x10068e3b8, 0x84)):
        code = extract(data, address, length)
        regions[name] = {"address": hex(address), "length": length,
                         "sha256": hashlib.sha256(code).hexdigest()}
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "decimctl_source_sha256": SOURCE_SHA256, "decimctl_source": "decimctl/__init__.py",
            "eeprom_snapshot_bytes": 128, "name_offset": 92, "name_length": 16,
            "decoding": "NUL-terminated bytes, ASCII display with replacement for non-ASCII",
            "ucp_runtime_record_offset": 0x1e, "ucp_regions": regions,
            "scope": "decimctl reads EEPROM separately. UCP refreshes and commits a runtime record; "
                     "the wire mapping and persistence are unverified. Read-only fixture feedback."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable, args.wheel), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Identity evidence is stale")
    else:
        OUTPUT.write_text(result)
