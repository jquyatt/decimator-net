"""Compare offline column normalization with isolated stock ARM code."""

import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import platform
import random
import re
import subprocess
import tempfile

from decimator_net.ucp_fixture import normalize_columns, columns_valid
from tools.ucp_kpa_format_trace import Image

START, END = 0x1006b121c, 0x1006b1488
FIELDS = ("window-4c", "window-50", "window-54", "window-58", "window-59")
OFFSETS = (0x4c, 0x50, 0x54, 0x58, 0x59)


def check(executable):
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise RuntimeError("native comparison requires Apple Silicon macOS")
    image = Image(executable.read_bytes())
    disassembly = subprocess.check_output([
        "xcrun", "llvm-objdump", "--disassemble", f"--start-address={START:#x}",
        f"--stop-address={END:#x}", str(executable)], text=True)
    lines = [".text", ".globl _native_columns", "_native_columns:"]
    count = 0
    allowed = {"sub", "str", "strb", "stp", "ldrb", "ldr", "ldp", "orr", "mov",
               "and", "cmp", "add", "madd", "lsl", "mul", "ret"}
    for line in disassembly.splitlines():
        match = re.match(r"([0-9a-f]+): [0-9a-f]+\s+(\S+)\s*(.*)", line)
        if not match:
            continue
        pc, op, args = int(match[1], 16), match[2], match[3].split(" <")[0]
        if not START <= pc < END:
            raise ValueError("unexpected instruction address")
        if op.startswith("b.") or op in ("b", "cbz", "cbnz"):
            target = re.search(r"0x[0-9a-f]+$", args)
            if not target or not START <= int(target[0], 16) < END:
                raise ValueError("branch outside isolated helper")
            args = args[:target.start()] + "Lpc" + target[0][2:]
        elif op not in allowed:
            raise ValueError(f"unexpected instruction {op}")
        lines.extend([f"Lpc{pc:x}:", f"{op} {args}"])
        count += 1
    if count != (END - START) // 4:
        raise ValueError("incomplete helper")
    with tempfile.TemporaryDirectory() as temp:
        source, library = Path(temp)/"columns.s", Path(temp)/"columns.dylib"
        source.write_text("\n".join(lines) + "\n")
        subprocess.run(["xcrun", "clang", "-arch", "arm64", "-dynamiclib", str(source),
                        "-o", str(library)], check=True, capture_output=True)
        native = ctypes.CDLL(str(library)).native_columns
        native.argtypes = [ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
                           ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        native.restype = ctypes.c_uint8
        rng = random.Random(0x121c)
        cases = 0
        for mode in range(4):
            for _ in range(100):
                n = rng.randrange(1, 17)
                runtime = ctypes.create_string_buffer(0x5c*n)
                records = []
                for i in range(n):
                    values = [rng.randrange(2048) for _ in range(3)] + [
                        rng.randrange(32), rng.randrange(16)]
                    record = dict(zip(FIELDS, values))
                    records.append(record)
                    for offset, value, size in zip(OFFSETS, values, (4, 4, 4, 1, 1)):
                        ctypes.memmove(ctypes.addressof(runtime) + i*0x5c + offset,
                                       value.to_bytes(size, "little"), size)
                native(mode, n, 0, runtime, ctypes.addressof(runtime) + 0x5c*n, None, None)
                for i, record in enumerate(records):
                    observed = {key: int.from_bytes(runtime.raw[i*0x5c+offset:i*0x5c+offset+size],
                                                    "little")
                                for key, offset, size in zip(FIELDS, OFFSETS, (4, 4, 4, 1, 1))}
                    expected = normalize_columns(record, mode)
                    if observed != expected or columns_valid(record, mode) != (observed == record):
                        raise ValueError(f"native column mismatch {mode}: {record} -> "
                                         f"native {observed}, offline {expected}")
                    cases += 1
    return {"schema_version": 1, "range": [hex(START), hex(END)],
            "range_sha256": hashlib.sha256(image.read(START, END - START)).hexdigest(),
            "windows_checked": cases, "differences": 0,
            "scope": "Isolated native column normalization across four modes."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(check(args.executable), indent=2) + "\n"
    if args.check:
        if args.output.read_text() != result:
            raise SystemExit("column evidence is stale")
    else:
        args.output.write_text(result)
