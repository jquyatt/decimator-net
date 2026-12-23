"""Evaluate the stock tally write-mask branch without executing UCP."""
from pathlib import Path
import argparse
import hashlib
import json

from tools.ucp_native_slice import extract

START = 0x1006c2b48
END = 0x1006c2b74
CODE_END = 0x1006c2be0


def masked_selection(image, flags, index):
    """Return the byte stock UCP would stage for its tally write.

    Interpret only the instructions in this branch. Unknown instructions,
    out-of-range branches and unexpected memory accesses fail closed.
    """
    code = extract(image, START, CODE_END - START)
    if len(flags) != 3 or any(type(v) is not int or v not in (0, 1) for v in flags):
        raise ValueError("expected three boolean panel flags")
    if type(index) is not int or not 0 <= index <= 255:
        raise ValueError("expected byte index")
    sp, panel = 0x1000, 0x2000
    regs = {9: panel, 31: sp}
    memory = {panel + offset: flag for offset, flag in zip((0x54, 0x55, 0x57), flags)}
    memory[sp + 3] = index
    pc = START

    def read(address):
        if address not in memory:
            raise ValueError("unexpected native memory read")
        return memory[address]

    for _ in range(32):
        if pc == END:
            return memory[sp + 3]
        if not START <= pc < CODE_END or pc % 4:
            raise ValueError("unexpected native branch")
        ins = int.from_bytes(code[pc-START:pc-START+4], "little")
        rd, rn = ins & 31, (ins >> 5) & 31
        next_pc = pc + 4
        if ins & 0xffc00000 == 0x39400000:  # LDRB unsigned immediate
            regs[rd] = read(regs[rn] + ((ins >> 10) & 0xfff))
        elif ins & 0xffc00000 == 0xf9400000:  # LDR X unsigned immediate
            address = regs[rn] + (((ins >> 10) & 0xfff) * 8)
            # This branch only loads the panel pointer from the stack.
            if address != sp + 8:
                raise ValueError("unexpected native pointer load")
            regs[rd] = panel
        elif ins & 0xffc00000 == 0x39000000:  # STRB
            address = regs[rn] + ((ins >> 10) & 0xfff)
            if address != sp + 3:
                raise ValueError("unexpected native store")
            memory[address] = regs[rd] & 255
        elif ins & 0x7e000000 == 0x34000000:  # CBZ / CBNZ W
            delta = (ins >> 5) & 0x7ffff
            delta = delta - (1 << 19) if delta & (1 << 18) else delta
            if (regs.get(rd, 0) != 0) == bool(ins & (1 << 24)):
                next_pc = pc + delta * 4
        elif ins & 0xfc000000 == 0x14000000:  # B
            delta = ins & 0x3ffffff
            delta = delta - (1 << 26) if delta & (1 << 25) else delta
            next_pc = pc + delta * 4
        elif ins & 0xff800000 == 0x12000000:  # AND W, low contiguous mask
            if (ins >> 16) & 63 or ((ins >> 10) & 63) not in (0, 1):
                raise ValueError("unsupported native bitmask")
            mask = (1 << (((ins >> 10) & 63) + 1)) - 1
            regs[rd] = regs[rn] & mask
        else:
            raise ValueError(f"unsupported native instruction {ins:08x} at {pc:x}")
        pc = next_pc
    raise ValueError("native branch did not terminate")


def report(image):
    from itertools import product
    return {
        "schema_version": 1,
        "executable_sha256": hashlib.sha256(image).hexdigest(),
        "range": [hex(START), hex(CODE_END)],
        "code_sha256": hashlib.sha256(extract(image, START, CODE_END - START)).hexdigest(),
        "scope": "Static ARM branch evaluation. Does not establish hardware behavior.",
        "cases": [{"flags": list(flags), "index": index,
                   "staged_byte": masked_selection(image, flags, index)}
                  for flags in product((0, 1), repeat=3) for index in range(4)],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(report(args.executable.read_bytes()), indent=2) + "\n"
    if args.check:
        if not args.output or args.output.read_text() != result:
            raise SystemExit("Native tally branch evidence is stale")
    elif args.output:
        args.output.write_text(result)
    else:
        print(result, end="")
