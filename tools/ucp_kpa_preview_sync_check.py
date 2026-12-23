"""Compare preview output indices with an isolated stock ARM dispatch."""

import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import platform
import re
import struct
import subprocess
import tempfile

from decimator_net.converter_preview_sync import output_index
from tools.ucp_kpa_format_trace import Image

START, END, TABLE = 0x1006da174, 0x1006da228, 0x1006dc1ec


def check(executable):
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise RuntimeError("native comparison requires Apple Silicon macOS")
    image = Image(executable.read_bytes())
    targets = [TABLE + struct.unpack("<i", image.read(TABLE + 4*i, 4))[0] for i in range(25)]
    disassembly = subprocess.check_output([
        "xcrun", "llvm-objdump", "--disassemble", f"--start-address={START:#x}",
        f"--stop-address={END:#x}", str(executable)], text=True)
    lines = [".text", ".globl _native_index", "_native_index:",
             "stp x29, x30, [sp, #-16]!", "sub sp, sp, #0x90", "add x29, sp, #0x90",
             "sturb w0, [x29, #-0x7c]", "sturb w1, [x29, #-0x7e]"]
    count = 0
    for line in disassembly.splitlines():
        match = re.match(r"([0-9a-f]+): [0-9a-f]+\s+(\S+)\s*(.*)", line)
        if not match:
            continue
        pc, op, args = int(match[1], 16), match[2], match[3].split(" <")[0]
        if not START <= pc < END:
            raise ValueError("unexpected instruction address")
        if op == "adr":
            if pc != 0x1006da1b4:
                raise ValueError("unexpected address reference")
            args = "x9, Ltable"
        elif op == "b" or op.startswith("b."):
            target = re.search(r"0x[0-9a-f]+$", args)
            if not target or not START <= int(target[0], 16) <= END:
                raise ValueError("branch outside dispatch")
            args = args[:target.start()] + "Lpc" + target[0][2:]
        elif op not in {"ldurb", "sturb", "cmp", "sub", "subs", "mov", "orr",
                        "nop", "ldrsw", "add", "br"}:
            raise ValueError(f"unexpected instruction {op}")
        lines.extend([f"Lpc{pc:x}:", f"{op} {args}"])
        count += 1
    if count != (END - START) // 4 or any(not START <= t < END for t in targets):
        raise ValueError("incomplete dispatch")
    lines.extend([f"Lpc{END:x}:", "ldurb w0, [x29, #-0x80]", "add sp, sp, #0x90",
                  "ldp x29, x30, [sp], #16", "ret", ".p2align 2", "Ltable:"])
    lines.extend(f".long Lpc{target:x} - Ltable" for target in targets)
    with tempfile.TemporaryDirectory() as temp:
        source, library = Path(temp)/"dispatch.s", Path(temp)/"dispatch.dylib"
        source.write_text("\n".join(lines) + "\n")
        subprocess.run(["xcrun", "clang", "-arch", "arm64", "-dynamiclib", str(source),
                        "-o", str(library)], check=True, capture_output=True)
        native = ctypes.CDLL(str(library)).native_index
        native.argtypes, native.restype = [ctypes.c_uint8, ctypes.c_uint8], ctypes.c_uint8
        mismatches = []
        for code in range(64):
            for reference in range(4):
                actual = native(code, reference)
                if actual != output_index(code, reference):
                    mismatches.append((code, reference, actual))
        if mismatches:
            raise ValueError(f"native dispatch mismatches {mismatches}")
    return {"schema_version": 1, "range": [hex(START), hex(END)],
            "range_sha256": hashlib.sha256(image.read(START, END - START)).hexdigest(),
            "cases": 256, "differences": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(check(args.executable), indent=2) + "\n"
    if args.check:
        if args.output.read_text() != result:
            raise SystemExit("preview dispatch evidence is stale")
    else:
        args.output.write_text(result)
