"""Verify stock converter-format byte writes in the pinned ARM64 image."""
import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_native_slice import EXECUTABLE_SHA256, extract
from tools.ucp_vfa_meter_refresh_trace import logical_immediate

OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-converter-format-write-v1.json"
PATHS = {
    "CPA": {"handler": 0x1006a0034, "selected_mask": 0x1006a00c8,
            "old_mask": 0x1006a00dc, "compare": 0x1006a00e4, "address": 0x1006a00fc,
            "write": 0x1006a0104, "cache": 0x1006a0114, "refresh": 0x10069d088, "mask": 31},
    "KPA": {"handler": 0x1006e1b18, "selected_mask": 0x1006e1bac,
            "old_mask": 0x1006e1bc0, "compare": 0x1006e1bc8, "address": 0x1006e1be0,
            "write": 0x1006e1be8, "cache": 0x1006e1bf8, "refresh": 0x1006d9d58, "mask": 63},
}


def projection(family, old_byte, selection):
    """Return the byte stock would send, or None when the masked value is unchanged."""
    mask = PATHS[family]["mask"]
    if not 0 <= old_byte <= 255 or not 0 <= selection <= 255:
        raise ValueError("expected bytes")
    selected = selection & mask
    return None if old_byte & mask == selected else selected


def build(data):
    def word(pc):
        return int.from_bytes(extract(data, pc, 4), "little")

    paths = {}
    for family, path in PATHS.items():
        mask = path["mask"]
        for key in ("selected_mask", "old_mask", "refresh"):
            if logical_immediate(word(path[key])) != mask:
                raise ValueError(f"unexpected {family} {key}")
        if word(path["compare"]) != 0x6b08013f or word(path["address"]) != 0x52800443:
            raise ValueError(f"unexpected {family} compare or address")
        branch = word(path["write"])
        delta = (branch & 0x3ffffff) ^ 0x2000000
        target = path["write"] + (delta - 0x2000000) * 4
        if branch >> 26 != 0b100101 or target != 0x10068eec8:
            raise ValueError(f"unexpected {family} write")
        if word(path["cache"]) != 0x3909e909:
            raise ValueError(f"unexpected {family} cache store")
        code = extract(data, path["handler"], path["cache"] + 4 - path["handler"])
        paths[family] = {k: hex(v) if k != "mask" else v for k, v in path.items()}
        paths[family]["handler_sha256"] = hashlib.sha256(code).hexdigest()
        paths[family]["wire_address"] = 0x22
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256, "paths": paths,
            "scope": "Stock compares masked values and writes the selected masked byte on change. "
                     "The offline fixture preserves bits outside the field. Hardware unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable.read_bytes()), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Converter format write evidence is stale")
    else:
        OUTPUT.write_text(result)
