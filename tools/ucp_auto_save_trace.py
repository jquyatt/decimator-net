"""Verify the native Auto Save Boolean writes and read-only projections."""
import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_native_slice import EXECUTABLE_SHA256, extract

OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-auto-save-v1.json"
PATHS = {
    "CPA": (0x1006a5d1c, 0x1006a5dd4, 0x1006a5dec, 0x1006a5df4, 0x1006a5e10, 0x10069ca78, 0x2f),
    "KPA": (0x1006eacb0, 0x1006ead68, 0x1006ead80, 0x1006ead88, 0x1006eada4, 0x1006d9694, 0x2f),
    "VFA": (0x1006ce900, 0x1006ce9bc, 0x1006ce9d4, 0x1006ce9dc, 0x1006ce9f8, 0x1006bf014, 0x5e),
}


def build(data):
    paths = {}
    for family, (handler, compare, address, write, settings, refresh, register) in PATHS.items():
        def word(pc):
            return int.from_bytes(extract(data, pc, 4), "little")

        def target(pc):
            instruction = word(pc)
            if instruction >> 26 != 0b100101:
                raise ValueError("expected native call")
            offset = ((instruction & 0x3ffffff) ^ 0x2000000) - 0x2000000
            return pc + 4 * offset

        if (word(compare) != (0x6b09011f if family == "VFA" else 0x6b08013f)
                or word(address) != (0x52800003 | (register << 5))
                or word(address + 4) != 0x320003e4
                or target(write) != 0x10068eec8 or target(settings) != 0x10068f3e8):
            raise ValueError(f"unexpected {family} write")
        # Each refresh tests bit zero of the cached byte.
        expected_load = 0x394ad908 if family == "VFA" else 0x394a1d08
        if word(refresh) != expected_load or (word(refresh + 4) & 0x7f000000) != 0x36000000 and family != "VFA":
            raise ValueError(f"unexpected {family} refresh")
        if family == "VFA" and word(refresh + 8) != 0x12000108:
            raise ValueError("unexpected VFA refresh mask")
        paths[family] = {"handler": hex(handler), "compare": hex(compare), "write": hex(write),
                         "register": register, "length": 1, "settings_call": hex(settings),
                         "refresh_load": hex(refresh),
                         "handler_sha256": hashlib.sha256(extract(data, handler, settings + 4 - handler)).hexdigest()}
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256, "paths": paths,
            "scope": "Stock projects bit 0 and writes a full Boolean byte, then calls the settings helper. "
                     "The offline interface exposes read-only feedback. Persistence remains unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable.read_bytes()), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Auto Save evidence is stale")
    else:
        OUTPUT.write_text(result)
