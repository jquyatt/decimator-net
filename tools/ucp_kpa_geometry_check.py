"""Compare input rectangles with an isolated copy of the pinned ARM helper."""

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

from decimator_net.converter_geometry import input_rectangle, output_rectangle, source_rectangle
from tools.ucp_kpa_format_trace import Image

START, END = 0x1006e272c, 0x1006e2ac8
ROUND = 0x10004acdc


def build_harness(executable, directory, end=END):
    """Relocate only the input math, its constant tables and rounding call."""
    image = Image(executable.read_bytes())
    disassembly = subprocess.check_output([
        "xcrun", "llvm-objdump", "--disassemble", f"--start-address={START:#x}",
        f"--stop-address={end:#x}", str(executable)], text=True)
    lines = [".text", ".globl _native_preview_input", "_native_preview_input:"]
    count = 0
    for line in disassembly.splitlines():
        match = re.match(r"([0-9a-f]+): [0-9a-f]+\s+(\S+)\s*(.*)", line)
        if not match:
            continue
        pc, op, args = int(match[1], 16), match[2], match[3].split(" <")[0]
        if not START <= pc < end:
            raise ValueError("unexpected instruction address")
        lines.append(f"Lpc{pc:x}:")
        if op == "adrp":
            if not args.startswith("x9, 0x10082a000"):
                raise ValueError("unexpected table reference")
            args = "x9, Ltable@PAGE"
        elif op == "bl":
            if args != hex(ROUND):
                raise ValueError("unexpected external call")
            args = "_native_round"
        elif op == "b" or op.startswith("b.") or op in ("cbz", "cbnz"):
            target = re.search(r"0x[0-9a-f]+$", args)
            if not target or not START <= int(target[0], 16) <= end:
                raise ValueError(f"branch leaves isolated helper at {pc:x}: {op} {args}")
            args = args[:target.start()] + "Lpc" + target[0][2:]
        elif op not in {"stp", "mov", "sub", "strb", "str", "stur", "ldr", "ldur",
                        "ldrb", "ldp", "lsl", "lsr", "add", "ucvtf", "fcvt", "fdiv",
                        "fmul", "fmov", "fcmp", "cmp", "asr"}:
            raise ValueError(f"unexpected instruction {op}")
        lines.append(f"\t{op} {args}")
        count += 1
    if count != (end - START) // 4:
        raise ValueError("incomplete helper disassembly")
    lines.extend([f"Lpc{end:x}:", "mov sp, x29", "ldp x29, x30, [sp], #0x10", "ret",
                  ".section __TEXT,__const", ".p2align 12", "Ltable:"])
    data = image.read(0x10082a000, 0xa90)
    lines.extend(".byte " + ",".join(str(b) for b in data[i:i+32])
                 for i in range(0, len(data), 32))
    assembly, source, library = (directory / name for name in ("helper.s", "round.c", "helper.dylib"))
    assembly.write_text("\n".join(lines) + "\n")
    source.write_text("#include <math.h>\nlong long native_round(double x) { return llrint(x); }\n")
    subprocess.run(["xcrun", "clang", "-arch", "arm64", "-dynamiclib", str(assembly),
                    str(source), "-o", str(library)], check=True, capture_output=True)
    return ctypes.CDLL(str(library))


def validated_tables(executable, evidence):
    data = json.loads(evidence.read_text())["refresh"]
    image = Image(executable.read_bytes())
    for name, base, count in (("full", 0x10082a1d0, 72), ("compact", 0x10082a650, 54)):
        modes = data["geometry_tables"][name]
        if len(modes) != count:
            raise ValueError("unexpected mode count")
        for i, mode in enumerate(modes):
            expected = struct.unpack("<4I", image.read(base + 16*i, 16))
            if (mode["width"], mode["height"], *mode["aspect"]) != expected:
                raise ValueError("mode evidence differs from native table")
    ratios = [list(struct.unpack("<2I", image.read(0x10082a9b0 + 8*i, 8))) for i in range(28)]
    if data["input_aspect_ratios"] != ratios:
        raise ValueError("aspect evidence differs from native table")
    return data


def check(executable, evidence, output=False, rectangles=False):
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise RuntimeError("native comparison requires Apple Silicon macOS")
    data = validated_tables(executable, evidence)
    checked, unavailable = 0, []
    with tempfile.TemporaryDirectory() as temp:
        library = build_harness(executable, Path(temp), 0x1006e3214 if output or rectangles else END)
        helper = library.native_preview_input
        helper.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_uint8] * 4
        helper.restype = None
        for name, modes in data["geometry_tables"].items():
            panel = ctypes.create_string_buffer(0x20)
            panel[0x1c] = bytes([name == "compact"])
            for index, mode in enumerate(modes):
                for aspect in range(28):
                    outputs = range(9 if name == "compact" else 11) if output or rectangles else (0,)
                    for out_index in outputs:
                        for scaling in (range(5) if rectangles else (0, 4) if output else (0,)):
                            result = ctypes.create_string_buffer(0xc4)
                            helper(panel, result, index, out_index, aspect, scaling)
                            for offset, function in (
                                ((0x6c, source_rectangle), (0x90, output_rectangle)) if rectangles else
                                ((0x90, output_rectangle),) if output else ((0x48, input_rectangle),)
                            ):
                                bounds = struct.unpack_from("<4I", result, offset)
                                observed = dict(zip(("left", "top", "right_inclusive", "bottom_inclusive"),
                                                    (ctypes.c_int32(v).value for v in bounds)))
                                predicted = (function(mode, modes[out_index], aspect, scaling, data["input_aspect_ratios"])
                                             if output or rectangles else function(mode, aspect, data["input_aspect_ratios"]))
                                if predicted is None:
                                    unavailable.append([name, index, out_index, aspect, scaling, hex(offset)])
                                elif predicted != observed:
                                    raise AssertionError((name, index, out_index, aspect, scaling, hex(offset), predicted, observed))
                            checked += 1
    return {"schema_version": 1, "executable_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
            "helper_range": [hex(START), hex(0x1006e3214 if output or rectangles else END)], "cases": checked,
            "unavailable": unavailable,
            "scope": ("Source and output rectangles for all five scaling modes. " if rectangles else
                      "Output rectangle for fit and stretch. " if output else "Input rectangle only. ")
                     + "Isolated ARM helper with llrint under default rounding."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--output", action="store_true", help="compare fit/stretch output bounds")
    parser.add_argument("--rectangles", action="store_true", help="compare all source and output bounds")
    args = parser.parse_args()
    print(json.dumps(check(args.executable, args.evidence, args.output, args.rectangles)))
