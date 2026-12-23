"""Compare offline overlay collision flags with the isolated stock ARM helper."""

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

from decimator_net.layout import encode_layout_fields, overlay_overlap_flags
from tools.ucp_kpa_format_trace import Image

START, END = 0x1006b1844, 0x1006b1d58


def check(executable):
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise RuntimeError("native comparison requires Apple Silicon macOS")
    image = Image(executable.read_bytes())
    disassembly = subprocess.check_output([
        "xcrun", "llvm-objdump", "--disassemble", f"--start-address={START:#x}",
        f"--stop-address={END:#x}", str(executable)], text=True)
    lines = [".text", ".globl _native_overlap", "_native_overlap:"]
    count = 0
    allowed = {"sub", "add", "stp", "strb", "str", "ldrb", "ldr", "ldp", "ldrsb",
               "lsl", "lsr", "subs", "mul", "tbz", "cbz", "mov", "orr", "and",
               "cmp", "madd", "ret"}
    for line in disassembly.splitlines():
        match = re.match(r"([0-9a-f]+): [0-9a-f]+\s+(\S+)\s*(.*)", line)
        if not match:
            continue
        pc, op, args = int(match[1], 16), match[2], match[3].split(" <")[0]
        if not START <= pc < END:
            raise ValueError("unexpected instruction address")
        if op.startswith("b.") or op in ("b", "cbz", "cbnz", "tbz", "tbnz"):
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
        source, library = Path(temp)/"overlap.s", Path(temp)/"overlap.dylib"
        source.write_text("\n".join(lines) + "\n")
        subprocess.run(["xcrun", "clang", "-arch", "arm64", "-dynamiclib", str(source),
                        "-o", str(library)], check=True, capture_output=True)
        native = ctypes.CDLL(str(library)).native_overlap
        native.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint8,
                           ctypes.c_void_p, ctypes.c_void_p]
        native.restype = ctypes.c_uint8
        rng = random.Random(1844)
        cases = 0
        for capacity in (4, 6, 9, 12, 16):
            for trial in range(80):
                n = 1 + trial % capacity
                changes = [{f"window-{key}": value for key, value in zip(
                    ("1c", "20", "24", "28", "2c", "30"),
                    (rng.randrange(2048), rng.randrange(2048), rng.randrange(4),
                     rng.randrange(2048), rng.randrange(2048), rng.randrange(4)))}
                    for _ in range(n)]
                payload = encode_layout_fields(bytes(128*n), capacity, dict(enumerate(changes)))
                runtime = ctypes.create_string_buffer(0x5c*n)
                for i, record in enumerate(changes):
                    for key, value in record.items():
                        offset = 0x5c*i + int(key.split("-")[1], 16)
                        ctypes.c_uint32.from_buffer(runtime, offset).value = value
                flags = ctypes.create_string_buffer(2*n)
                native(flags, 31, n, runtime, ctypes.addressof(runtime) + 0x5c*n)
                expected = [bool(v) for v in flags.raw[:2*n]]
                observed = [v for pair in overlay_overlap_flags(payload, capacity) for v in pair]
                if observed != expected:
                    raise ValueError(f"native overlap mismatch at capacity {capacity}, trial {trial}: "
                                     f"{changes} native={expected} offline={observed}")
                cases += 1
    return {"schema_version": 1, "range": [hex(START), hex(END)],
            "range_sha256": hashlib.sha256(image.read(START, END - START)).hexdigest(),
            "cases": cases, "differences": 0, "scope": "Isolated native overlay collision flags."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(check(args.executable), indent=2) + "\n"
    if args.check:
        if args.output.read_text() != result:
            raise SystemExit("overlay overlap evidence is stale")
    else:
        args.output.write_text(result)
