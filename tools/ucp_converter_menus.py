"""Recover converter menu labels from the pinned ARM constructors."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import extract, EXECUTABLE_SHA256

# The constructor passes contiguous arrays of UTF-16 pointers to 0x10068b410.
# The SD input/output selectors reuse the three pointers at frame -0x100.
RANGES = {
    "cpa-converter-format": (0x100697318, 0x1006974f4, 0x560, 28, "0x1006a0034"),
    "converter-format": (0x1006d0110, 0x1006d04bc, 0x828, 57, "0x1006e1b18"),
    "input-image-aspect": (0x1006d18e4, 0x1006d1ab4, 0x2a8, 28, "0x1006e48b0"),
    "output-image-aspect": (0x1006d1af4, 0x1006d1b54, 0x800, 5, "0x1006e49cc"),
}
SD_POINTERS = (0x10082d72c, 0x10082d74c, 0x10082d76c)


def stack_literals(executable, start, end, first, count):
    disassembly = subprocess.check_output([
        "xcrun", "llvm-objdump", "--disassemble", f"--start-address={start:#x}",
        f"--stop-address={end:#x}", str(executable)], text=True)
    registers, slots = {}, {}
    for line in disassembly.splitlines():
        match = re.match(r"[0-9a-f]+: [0-9a-f]+\s+(\S+)\s*(.*)", line)
        if not match:
            continue
        op, args = match.groups()
        if op == "adrp":
            m = re.match(r"(x\d+), (0x[0-9a-f]+)", args)
            if m:
                registers[m[1]] = int(m[2], 16)
        elif op == "add":
            m = re.fullmatch(r"(x\d+), (x\d+), #(0x[0-9a-f]+)", args)
            if m and m[2] in registers:
                registers[m[1]] = registers[m[2]] + int(m[3], 16)
        elif op == "str":
            m = re.fullmatch(r"(x\d+), \[sp, #(0x[0-9a-f]+)\]", args)
            if m and first <= int(m[2], 16) < first + count * 8:
                if m[1] not in registers:
                    raise ValueError("unresolved constructor pointer")
                slots[int(m[2], 16)] = registers[m[1]]
    return [slots[first + i * 8] for i in range(count)]



def constructor_arrays(executable, start, end, counts):
    """Track stack pointers and callee-saved registers through the CPA constructor."""
    text = subprocess.check_output([
        "xcrun", "llvm-objdump", "--disassemble", f"--start-address={start:#x}",
        f"--stop-address={end:#x}", str(executable)], text=True)
    registers, stack, arrays = {}, {}, {}
    base = 0x100000
    for line in text.splitlines():
        m = re.match(r"([0-9a-f]+): [0-9a-f]+\s+(\S+)\s*(.*)", line)
        if not m:
            continue
        pc, op, args = int(m[1], 16), m[2], m[3]
        if op == "adrp":
            a = re.match(r"(x\d+), (0x[0-9a-f]+)", args)
            if a:
                registers[a[1]] = int(a[2], 16)
        elif op == "add":
            a = re.fullmatch(r"(x\d+), (x\d+|sp), #(0x[0-9a-f]+)", args)
            if a:
                origin = base if a[2] == "sp" else registers.get(a[2])
                if origin is None:
                    registers.pop(a[1], None)
                else:
                    registers[a[1]] = origin + int(a[3], 16)
        elif op == "str":
            a = re.fullmatch(r"(x\d+), \[sp, #(0x[0-9a-f]+)\]", args)
            if a:
                stack[int(a[2], 16)] = registers.get(a[1])
        elif op == "stp":
            a = re.fullmatch(r"(x\d+), (x\d+), \[sp, #(0x[0-9a-f]+)\]", args)
            if a:
                offset = int(a[3], 16)
                stack[offset], stack[offset+8] = registers.get(a[1]), registers.get(a[2])
        elif op == "ldr":
            a = re.fullmatch(r"(x\d+), \[sp, #(0x[0-9a-f]+)\]", args)
            if a:
                registers[a[1]] = stack.get(int(a[2], 16))
        elif op == "bl":
            if args.startswith("0x10068b410"):
                if pc in counts:
                    if pc == 0x100697a40:
                        # This call uses a three-pointer array at x29-0xe0.
                        arrays[pc] = [registers.get(r) for r in ("x19", "x22", "x21")]
                    else:
                        offset = registers["x3"] - base
                        arrays[pc] = [stack.get(offset + 8*i) for i in range(counts[pc])]
            for i in range(19):
                registers.pop(f"x{i}", None)
    return arrays

def build(executable):
    data = executable.read_bytes()
    image = Image(data)  # Rejects any other executable.
    menus = {}
    for name, (start, end, first, count, handler) in RANGES.items():
        pointers = stack_literals(executable, start, end, first, count)
        menus[name] = {
            "constructor_range": [hex(start), hex(end)],
            "constructor_sha256": hashlib.sha256(extract(data, start, end-start)).hexdigest(),
            "handler": handler,
            "items": [{"label": image.literal(pointer), "value": str(i), "index": i,
                       "literal": hex(pointer)} for i, pointer in enumerate(pointers)],
        }
    arrays = constructor_arrays(executable, 0x100697570, 0x100697a44,
                                {0x100697794: 31, 0x1006978d0: 11,
                                 0x1006979a0: 11, 0x100697a40: 3})
    for name, pc, handler in (
            ("sd-to-sd-aspect", 0x100697794, "0x1006a013c"),
            ("sd-to-hd-aspect", 0x1006978d0, "0x1006a0244"),
            ("hd-to-sd-aspect", 0x1006979a0, "0x1006a034c"),
            ("hd-to-hd-aspect", 0x100697a40, "0x1006a0454")):
        pointers = arrays[pc]
        menus["cpa-" + name] = {
            "constructor_range": ["0x100697570", "0x100697a44"],
            "constructor_sha256": hashlib.sha256(extract(data, 0x100697570, 0x4d4)).hexdigest(),
            "handler": handler,
            "items": [{"label": image.literal(pointer), "value": str(i), "index": i,
                       "literal": hex(pointer)} for i, pointer in enumerate(pointers)],
        }
    for name, handler in (("sd-input-aspect", "0x1006e4698"), ("sd-output-aspect", "0x1006e47a4")):
        menus[name] = {"constructor_range": ["0x1006d0f64", "0x1006d1030"],
                       "constructor_sha256": hashlib.sha256(extract(data, 0x1006d0f64, 0xcc)).hexdigest(),
                       "handler": handler,
                       "items": [{"label": image.literal(pointer), "value": str(i), "index": i,
                                  "literal": hex(pointer)} for i, pointer in enumerate(SD_POINTERS)]}
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "scope": "Converter panel constructor order. Values are selector indices, not complete register bytes.",
            "menus": menus}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable), indent=2) + "\n"
    if args.check:
        if args.output.read_text() != result:
            raise SystemExit("KPA menu evidence is stale")
    else:
        args.output.write_text(result)
