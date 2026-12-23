"""Check the isolated native preset byte stores against the offline presets."""

import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
import tempfile

from decimator_net.fleet import VFA_GRATICULE_PRESETS
from tools.ucp_kpa_format_trace import Image

START, END = 0x1006caf80, 0x1006cb158


def check(executable):
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise RuntimeError("native comparison requires Apple Silicon macOS")
    image = Image(executable.read_bytes())
    disassembly = subprocess.check_output([
        "xcrun", "llvm-objdump", "--disassemble", f"--start-address={START:#x}",
        f"--stop-address={END:#x}", str(executable)], text=True)
    lines = [".text", ".globl _native_preset", "_native_preset:",
             "stp x29, x30, [sp, #-16]!", "sub sp, sp, #0x100", "add x29, sp, #0x100",
             "stur x1, [x29, #-0xa8]", "stur wzr, [x29, #-0x94]",
             "stur w0, [x29, #-0x90]", "mov w3, #0x14", "mov w4, #0xb4"]
    count = 0
    for line in disassembly.splitlines():
        match = re.match(r"([0-9a-f]+): [0-9a-f]+\s+(\S+)\s*(.*)", line)
        if not match:
            continue
        pc, op, args = int(match[1], 16), match[2], match[3].split(" <")[0]
        if not START <= pc < END:
            raise ValueError("unexpected instruction address")
        args = re.sub(r"\bw25\b", "w3", re.sub(r"\bw23\b", "w4", args))
        if op == "b" or op.startswith("b.") or op in ("cbz", "cbnz"):
            target = re.search(r"0x[0-9a-f]+$", args)
            if not target or not START <= int(target[0], 16) <= END:
                raise ValueError("branch outside isolated preset")
            args = args[:target.start()] + "Lpc" + target[0][2:]
        elif op not in {"ldur", "strb", "mov", "orr", "add", "sub", "cmn"}:
            raise ValueError(f"unexpected instruction {op}")
        lines.extend([f"Lpc{pc:x}:", f"{op} {args}"])
        count += 1
    if count != (END - START) // 4:
        raise ValueError("incomplete preset code")
    lines.extend([f"Lpc{END:x}:", "add sp, sp, #0x100", "ldp x29, x30, [sp], #16", "ret"])
    with tempfile.TemporaryDirectory() as temp:
        source, library = Path(temp)/"preset.s", Path(temp)/"preset.dylib"
        source.write_text("\n".join(lines) + "\n")
        subprocess.run(["xcrun", "clang", "-arch", "arm64", "-dynamiclib", str(source),
                        "-o", str(library)], check=True, capture_output=True)
        native = ctypes.CDLL(str(library)).native_preset
        native.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        native.restype = None
        for tag, name in enumerate(("anamorphic", "letterbox", "pillarbox")):
            result = ctypes.create_string_buffer(8)
            native(tag, result)
            if result.raw != VFA_GRATICULE_PRESETS[name]:
                raise ValueError(f"native preset differs for {name}: {result.raw.hex()}")
    return {"schema_version": 1, "range": [hex(START), hex(END)],
            "range_sha256": hashlib.sha256(image.read(START, END - START)).hexdigest(),
            "cases": 3, "differences": 0, "scope": "Isolated native preset bytes only."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(check(args.executable), indent=2) + "\n"
    if args.check:
        if args.output.read_text() != result:
            raise SystemExit("graticule preset evidence is stale")
    else:
        args.output.write_text(result)
