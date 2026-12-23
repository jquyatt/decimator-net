"""Trace the pinned ARM64 KPA format helper without executing UCP code.

This deliberately small interpreter accepts only the instructions and string
helpers used by 0x1006dc250. Unknown instructions or calls fail closed.
"""
import argparse
import hashlib
import json
import re
import struct
import subprocess
from pathlib import Path

from tools.ucp_native_slice import EXECUTABLE_SHA256

ENTRY = 0x1006dc250
END = 0x1006e0248


class Image:
    def __init__(self, data):
        if hashlib.sha256(data).hexdigest() != EXECUTABLE_SHA256:
            raise ValueError("unexpected UCP executable hash")
        self.data = data
        self.segments = []
        count = struct.unpack_from("<I", data, 16)[0]
        pos = 32
        for _ in range(count):
            cmd, size = struct.unpack_from("<II", data, pos)
            if cmd == 0x19:
                vm, _, offset, length = struct.unpack_from("<4Q", data, pos + 24)
                self.segments.append((vm, offset, length))
            if size < 8:
                raise ValueError("invalid Mach-O command")
            pos += size

    def read(self, address, size):
        for vm, offset, length in self.segments:
            if vm <= address and address + size <= vm + length:
                start = offset + address - vm
                return self.data[start:start + size]
        raise ValueError(f"unmapped image address {address:x}")

    def literal(self, address):
        size = int.from_bytes(self.read(address - 4, 4), "little")
        if size > 200:
            raise ValueError("invalid string literal")
        return self.read(address, size * 2).decode("utf-16le")


def instructions(lines, start=ENTRY, end=END):
    result = {}
    for line in lines:
        match = re.match(r"([0-9a-f]+)\t(\S+)\s*(.*)", line)
        if not match:
            continue
        pc = int(match[1], 16)
        if start <= pc < end:
            operand = match[3].strip()
            result[pc] = match[2], operand
    if start not in result:
        raise ValueError("missing helper disassembly")
    return result


def split_operands(s):
    return [part.strip() for part in re.split(r",(?![^\[]*\])", s)] if s else []


def trace(image, code, low, status, entry=ENTRY, legacy=False):
    regs = {"sp": 0x100000, "x0": 0x200000, "x1": low, "x2": status,
            "x3": 0x300100, "x4": 0x300108, "x8": 0x300000}
    memory, strings = ({0x20001c: int(legacy)} if legacy else {}), {}
    next_string = 0x400000
    flags = (0, 0, 32)

    def reg(r):
        if r in ("wzr", "xzr"):
            return 0
        return regs.get("x" + r[1:] if r.startswith("w") else r, 0) & (
            0xffffffff if r.startswith("w") else 0xffffffffffffffff)

    def put(r, v):
        if r in ("wzr", "xzr"):
            return
        regs["x" + r[1:] if r.startswith("w") else r] = v & (
            0xffffffff if r.startswith("w") else 0xffffffffffffffff)

    def number(s):
        return int(s.lstrip("#"), 0)

    def val(s):
        return number(s) if s.startswith("#") else reg(s)

    def load(a, n):
        return sum(memory.get(a+i, 0) << (8*i) for i in range(n))

    def store(a, v, n):
        for i in range(n):
            memory[a+i] = (v >> (8*i)) & 255

    def string_at(handle):
        if handle not in strings:
            raise ValueError("unknown string handle")
        return strings[handle]

    def string_store(a, value):
        nonlocal next_string
        next_string += 8
        strings[next_string] = value
        store(a, next_string, 8)

    def address(s):
        m = re.fullmatch(r"\[([^\]]+)\](!?)", s)
        if not m:
            raise ValueError(f"bad address {s}")
        parts = [v.strip() for v in m[1].split(",")]
        a = reg(parts[0])
        if len(parts) > 1:
            a += val(parts[1]) << (int(parts[2].split()[-1][1:], 0) if len(parts) > 2 else 0)
        if m[2]:
            put(parts[0], a)
        return a

    def condition(cond):
        a, b, width = flags
        mask = (1 << width)-1
        a, b = a & mask, b & mask
        signed = lambda v: v-(1 << width) if v & (1 << (width-1)) else v
        return {"eq": a == b, "ne": a != b, "hi": a > b,
                "gt": signed(a) > signed(b), "le": signed(a) <= signed(b)}[cond]

    pc = entry
    for _ in range(1000):
        op, raw = code[pc]
        operand, _, comment = raw.partition(";")
        args = split_operands(operand.strip())
        following = pc + 4
        if op == "ret":
            return string_at(load(0x300000, 8)), load(0x300100, 1), load(0x300108, 1)
        if op == "nop":
            pass
        elif op in ("mov", "adr", "adrp"):
            if op == "adr":
                v = pc + number(args[1])
            elif op == "adrp":
                v = int(comment.strip(), 16)
            else:
                v = val(args[1])
            put(args[0], v)
        elif op in ("add", "sub", "and", "orr"):
            a, b = val(args[1]), val(args[2])
            v = {"add": lambda: a+b, "sub": lambda: a-b,
                 "and": lambda: a & b, "orr": lambda: a | b}[op]()
            put(args[0], v)
        elif op == "lsr":
            put(args[0], reg(args[1]) >> number(args[2]))
        elif op in ("ubfx", "bfi"):
            dest, source, shift, width = args
            shift, width = number(shift), number(width)
            mask = (1 << width)-1
            v = (reg(source) >> shift) & mask if op == "ubfx" else (
                (reg(dest) & ~(mask << shift)) | ((reg(source) & mask) << shift))
            put(dest, v)
        elif op in ("ldr", "ldrb", "ldurb", "ldur", "ldrsw"):
            a = address(args[1])
            n = 1 if op.endswith("b") else (4 if op == "ldrsw" or args[0].startswith("w") else 8)
            if op == "ldrsw":
                v = int.from_bytes(image.read(a, 4), "little", signed=True)
            else:
                v = load(a, n)
            put(args[0], v)
        elif op in ("str", "strb", "sturb", "stur"):
            a = address(args[1])
            n = 1 if op.endswith("b") else (4 if args[0].startswith("w") else 8)
            store(a, reg(args[0]), n)
        elif op in ("stp", "ldp"):
            a = address(args[2])
            n = 4 if args[0].startswith("w") else 8
            if op == "stp":
                store(a, reg(args[0]), n)
                store(a+n, reg(args[1]), n)
            else:
                put(args[0], load(a, n))
                put(args[1], load(a+n, n))
                if len(args) == 4:
                    put("sp", reg("sp") + number(args[3]))
        elif op == "cmp":
            flags = (val(args[0]), val(args[1]), 32 if args[0].startswith("w") else 64)
        elif op == "b" or op.startswith("b."):
            if op == "b" or condition(op[2:]):
                following = int(args[0], 16)
        elif op == "cbz":
            if reg(args[0]) == 0:
                following = int(args[1], 16)
        elif op == "br":
            following = reg(args[0])
        elif op == "bl":
            target = int(args[0], 16)
            if target == 0x1000533b0:
                string_store(reg("x0"), image.literal(reg("x1")))
            elif target == 0x100054420:
                string_store(reg("x0"), string_at(reg("x1")) + image.literal(reg("x2")))
            elif target == 0x100049bac:
                string_store(reg("x0"), string_at(reg("x1")))
            elif target != 0x100049ca4:
                raise ValueError(f"unknown helper {target:x}")
        else:
            raise ValueError(f"unsupported instruction {pc:x}: {op} {raw}")
        pc = following
    raise ValueError("instruction limit exceeded")


def load_instructions(executable, start=ENTRY, end=END):
    with subprocess.Popen(["otool", "-tvV", str(executable)], stdout=subprocess.PIPE,
                          text=True) as process:
        code = instructions(process.stdout, start, end)
        if process.wait():
            raise SystemExit("otool failed")
    return code


def generate(image, code):
    entries, indices, rows = [], {}, []
    for selector in range(32):
        row = []
        for low in range(512):
            status = 0x40 | (selector << 1) | (low >> 8)
            text, locked, aspect = trace(image, code, low & 255, status)
            if locked != 1:
                raise ValueError("unexpected native lock result")
            entry = (text, aspect)
            if entry not in indices:
                indices[entry] = len(entries)
                entries.append(entry)
            row.append(indices[entry])
        rows.append(row)
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "scope": "KPA native format helper, locked input. Row is status bits 1–5, column is 9-bit format.",
            "entries": entries, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--sample", nargs=2, metavar=("LOW", "STATUS"),
                        help="trace one pair of bytes, in Python integer notation")
    parser.add_argument("--generate", type=Path, help="write the complete KPA format lookup to a new file")
    args = parser.parse_args()
    image = Image(args.executable.read_bytes())
    code = load_instructions(args.executable)
    if args.generate:
        with args.generate.open("x", encoding="utf-8") as out:
            json.dump(generate(image, code), out, separators=(",", ":"))
            out.write("\n")
    elif args.sample:
        low, status = (int(v, 0) for v in args.sample)
        print(json.dumps(trace(image, code, low, status)))
    else:
        raise SystemExit("use --sample LOW STATUS")


if __name__ == "__main__":
    main()
