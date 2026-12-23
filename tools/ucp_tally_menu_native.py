"""Evaluate the pinned ARM64 tally menu gates without executing UCP."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path

from tools.ucp_native_slice import EXECUTABLE_SHA256, extract

START, END = 0x1006b9df0, 0x1006b9e84
FLAGS = (0x4f, 0x50, 0x51, 0x53, 0x54, 0x55, 0x57)
OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-tally-menu-gates-v1.json"


def evaluate(code, flags):
    if len(flags) != len(FLAGS) or any(v not in (0, 1) for v in flags):
        raise ValueError("expected seven boolean flags")
    panel, fp = 0x2000, 0x1000
    memory = {panel + k: v for k, v in zip(FLAGS, flags)}
    regs = {29: fp, 9: panel}
    pc = START
    visible = False
    for _ in range(50):
        if pc == 0x1006bbe28 or pc == 0x1006bbe38:
            return "hidden"
        if pc == 0x1006b9e20:
            visible = True
            regs[9] = panel
            pc = 0x1006b9e2c
            continue
        if pc == 0x1006b9e64:
            if not visible:
                raise ValueError("unexpected gate")
            regs[9] = panel
            pc = 0x1006b9e70
            continue
        if pc == 0x1006b9e84:
            return "short"
        if pc == 0x1006b9ec4:
            return "full"
        if not START <= pc < 0x1006b9ec4:
            raise ValueError("unexpected branch")
        ins = int.from_bytes(code[pc-START:pc-START+4], "little")
        rd, rn = ins & 31, (ins >> 5) & 31
        nxt = pc + 4
        if ins & 0xffc00000 == 0x39400000:  # LDRB
            regs[rd] = memory[regs[rn] + ((ins >> 10) & 0xfff)]
        elif ins & 0xffe00c00 == 0xf8400000:  # LDUR X
            imm = (ins >> 12) & 511
            if rn != 29 or imm != 0x1e8:
                raise ValueError("unexpected pointer load")
            regs[rd] = panel
        elif ins & 0x7e000000 == 0x34000000:  # CBZ / CBNZ
            delta = (ins >> 5) & 0x7ffff
            if delta & (1 << 18):
                delta -= 1 << 19
            if bool(regs[rd]) == bool(ins & (1 << 24)):
                nxt = pc + delta * 4
        else:
            raise ValueError(f"unsupported instruction {ins:08x} at {pc:x}")
        pc = nxt
    raise ValueError("gate did not terminate")


def build(data):
    # Include the full-menu branch target in the slice.
    code = extract(data, START, 0x1006b9ec8 - START)
    cases = []
    for flags in itertools.product((0, 1), repeat=len(FLAGS)):
        result = evaluate(code, flags)
        cases.append({"flags": list(flags), "menu": result})
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "range": [hex(START), hex(START + len(code))],
            "code_sha256": hashlib.sha256(code).hexdigest(),
            "flag_offsets": list(FLAGS), "cases": cases,
            "scope": "Static menu gates only. Flag values on physical devices remain unverified."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable.read_bytes()), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Tally menu evidence is stale")
    else:
        OUTPUT.write_text(result)
