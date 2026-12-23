"""Trace stock converter test audio menu strings and byte writes."""

import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_converter_menus import constructor_arrays
from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import EXECUTABLE_SHA256, extract


PANELS = {
    "CPA": (0x10069827c, 0x100698404, (0x100698358, 0x100698404),
            (0x1006a0e60, 0x1006a0f68)),
    "KPA": (0x1006d0d70, 0x1006d0ed4, (0x1006d0e28, 0x1006d0ed4),
            (0x1006e251c, 0x1006e2624)),
    "VFA": (0x1006b32e4, 0x1006b33c0, (0x1006b33c0,), (0x1006c1e74,)),
}


def build(executable):
    data = executable.read_bytes()
    image = Image(data)
    panels = {}
    for panel, (start, end, calls, handlers) in PANELS.items():
        arrays = constructor_arrays(executable, start, end + 4, {pc: 4 for pc in calls})
        controls = {}
        fields = (("test-audio", 0x0f),) if panel == "VFA" else (
            ("sdi-test-audio", 0x82), ("hdmi-test-audio", 0x83))
        for (name, address), call, handler in zip(fields, calls, handlers, strict=True):
            pointers = arrays[call]
            if len(pointers) != 4 or any(pointer is None for pointer in pointers):
                raise ValueError("unresolved test audio menu")
            if int.from_bytes(extract(data, handler + 0x94, 4), "little") != 0x12000409:
                raise ValueError("unexpected native two-bit mask")
            address_instruction = 0x32000fe3 if panel == "VFA" else 0x52800003 | (address << 5)
            if int.from_bytes(extract(data, handler + 0xc8, 4), "little") != address_instruction:
                raise ValueError("unexpected native register address")
            branch = int.from_bytes(extract(data, handler + 0xd0, 4), "little")
            target = handler + 0xd0 + ((((branch & 0x03ffffff) ^ 0x02000000) - 0x02000000) * 4)
            if branch >> 26 != 0b100101 or target != 0x10068eec8:
                raise ValueError("unexpected native byte write")
            controls[name] = {
                "constructor_call": hex(call), "handler": hex(handler), "address": address,
                "mask": 3, "write": "full byte containing masked menu index",
                "handler_sha256": hashlib.sha256(extract(data, handler, 0x108)).hexdigest(),
                "items": [{"index": i, "label": image.literal(pointer), "literal": hex(pointer)}
                          for i, pointer in enumerate(pointers)]}
        panels[panel] = controls
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256, "panels": panels,
            "scope": "Native menu literals and write instructions. Physical audio behavior unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable), indent=2) + "\n"
    if args.check:
        if args.output.read_text() != result:
            raise SystemExit("Test audio evidence is stale")
    else:
        args.output.write_text(result)
