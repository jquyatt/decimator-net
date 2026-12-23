"""Compare the offline overlay position clamp with the isolated native helper."""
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

from decimator_net.ucp_fixture import normalize_overlay_positions
from tools.ucp_native_slice import extract

START, END = 0x1006b0de4, 0x1006b1084
FIELDS = ("window-1c", "window-20", "window-24", "window-28", "window-2c", "window-30")
OFFSETS = (0x1c, 0x20, 0x24, 0x28, 0x2c, 0x30)


def check(executable):
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise RuntimeError("native comparison requires Apple Silicon macOS")
    code = extract(executable.read_bytes(), START, END - START)
    disassembly = subprocess.check_output([
        "xcrun", "llvm-objdump", "--disassemble", f"--start-address={START:#x}",
        f"--stop-address={END:#x}", str(executable)], text=True)
    lines = [".text", ".globl _native_positions", "_native_positions:"]
    allowed = {"add", "and", "cmp", "ldr", "ldrb", "lsl", "mov", "mul", "orr",
               "ret", "stp", "str", "strb", "sub"}
    count = 0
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
        source, library = Path(temp)/"positions.s", Path(temp)/"positions.dylib"
        source.write_text("\n".join(lines) + "\n")
        subprocess.run(["xcrun", "clang", "-arch", "arm64", "-dynamiclib", str(source),
                        "-o", str(library)], check=True, capture_output=True)
        native = ctypes.CDLL(str(library)).native_positions
        native.argtypes = [ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
                           *([ctypes.c_void_p] * 4)]
        native.restype = ctypes.c_uint8
        rng = random.Random(0x0de4)
        cases = 0
        for mode in range(4):
            for _ in range(100):
                n = rng.randrange(1, 17)
                runtime = ctypes.create_string_buffer(0x5c*n)
                records = []
                for i in range(n):
                    values = [rng.randrange(4) if key in ("window-24", "window-30")
                              else rng.randrange(2048) for key in FIELDS]
                    records.append(dict(zip(FIELDS, values, strict=True)))
                    for offset, value in zip(OFFSETS, values, strict=True):
                        ctypes.c_uint32.from_buffer(runtime, 0x5c*i+offset).value = value
                native(mode, n, 0, runtime, None, None, None)
                for i, record in enumerate(records):
                    actual = {key: ctypes.c_uint32.from_buffer(runtime, 0x5c*i+offset).value
                              for key, offset in zip(FIELDS, OFFSETS, strict=True)}
                    expected = normalize_overlay_positions(record, mode)
                    if actual != expected:
                        raise ValueError(f"native clamp mismatch {mode}: {record} {actual} {expected}")
                    cases += 1
    return {"schema_version": 1, "range": [hex(START), hex(END)],
            "range_sha256": hashlib.sha256(code).hexdigest(), "windows_checked": cases,
            "differences": 0, "scope": "Isolated native overlay position clamp across four frame modes."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(check(args.executable), indent=2) + "\n"
    if args.check:
        if args.output.read_text() != result:
            raise SystemExit("overlay position evidence is stale")
    else:
        args.output.write_text(result)
