"""Check converter preset constants and buffer ordering in the pinned UCP image."""
import argparse
import json
from pathlib import Path
import struct

from decimator_net.fleet import CONVERTER_GRATICULE_PRESETS
from tools.ucp_kpa_format_trace import Image
from tools.ucp_audio_routing_trace import branch_target, register_immediate
from tools.ucp_native_slice import EXECUTABLE_SHA256

FAMILIES = {
    "CPA": {"wrappers": (0x1006a3de8, 0x1006a3e2c, 0x1006a3e70),
            "helper": 0x1006a3724, "calls": (0x1006a383c, 0x1006a38fc)},
    "KPA": {"wrappers": (0x1006e78a0, 0x1006e78e4, 0x1006e7928),
            "helper": 0x1006e71dc, "calls": (0x1006e72f4, 0x1006e73b4)},
}
WRITE = 0x10068eec8


def words(image, address, size):
    return struct.unpack(f"<{size // 4}I", image.read(address, size))


def buffer_order(image, helper, stop):
    # Track only byte loads/stores with x29 as base. The incoming w8 byte
    # occupies the stack argument slot. The two output buffers are assembled
    # before the first write call.
    memory = {0x10: 8}
    regs = {i: i for i in range(1, 9)}
    code = words(image, helper + 0x2c, stop - helper - 0x2c)
    for word in code:
        op = word & 0xffe00c00
        if op not in (0x38000000, 0x38400000) or (word >> 5) & 31 != 29:
            continue
        offset = (word >> 12) & 0x1ff
        if offset & 0x100:
            offset -= 0x200
        reg = word & 31
        if op == 0x38000000:
            if reg not in regs:
                raise ValueError("unknown byte source")
            memory[offset] = regs[reg]
        else:
            regs[reg] = memory[offset]
    return tuple(memory[i] for i in range(-0x48, -0x44)), tuple(memory[i] for i in range(-0x4c, -0x48))


def check(image):
    result = {}
    for family, spec in FAMILIES.items():
        helper, calls = spec["helper"], spec["calls"]
        for pc, address, pointer in zip(calls, (0x51, 0x56), (0xd10123a2, 0xd10133a2), strict=True):
            code = words(image, pc - 12, 16)
            if code[0] != pointer or register_immediate(code[1]) != address or code[2] != 0x321e03e4 or branch_target(pc, code[3]) != WRITE:
                raise ValueError("unexpected converter graticule write arguments")
        # Both helpers use the same byte assembly before their first write.
        first, second = buffer_order(image, helper, calls[0])
        presets = {}
        for (name, expected), wrapper in zip(CONVERTER_GRATICULE_PRESETS.items(), spec["wrappers"], strict=True):
            code = words(image, wrapper + 16, 32)
            args = {}
            for word in code:
                if word & 0xffe00000 != 0x52800000:
                    raise ValueError("unexpected preset constant instruction")
                args[word & 31] = (word >> 5) & 0xffff
            if set(args) != set(range(1, 9)):
                raise ValueError("missing preset argument")
            if words(image, wrapper + 48, 4)[0] != 0x390003e8 or branch_target(wrapper + 52, words(image, wrapper + 52, 4)[0]) != helper:
                raise ValueError("unexpected preset helper call")
            actual = tuple(tuple(args[r] for r in block) for block in (first, second))
            if actual != expected:
                raise ValueError(f"{family} {name}: {actual} != {expected}")
            presets[name] = {"wrapper": hex(wrapper), "blocks": [list(b) for b in actual]}
        result[family] = {"helper": hex(helper), "write_calls": list(map(hex, calls)), "presets": presets}
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "write_helper": hex(WRITE), "blocks": [{"address": 0x51, "length": 4},
                                                   {"address": 0x56, "length": 4}],
            "families": result, "scope": "Static native argument and byte-order check. Hardware unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = json.dumps(check(Image(args.executable.read_bytes())), indent=2) + "\n"
    if args.check:
        if not args.output or args.output.read_text() != output:
            raise SystemExit("converter graticule evidence is stale")
    elif args.output:
        args.output.write_text(output)
    else:
        print(output, end="")
