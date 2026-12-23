"""Trace unlabeled layout combo menus without assigning semantic names."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import EXECUTABLE_SHA256, extract


def pointers(executable, start, call, count):
    """Track literal addresses through the constructor's stack arrays."""
    text = subprocess.check_output([
        "xcrun", "llvm-objdump", "--disassemble", f"--start-address={start:#x}",
        f"--stop-address={call + 4:#x}", str(executable)], text=True)
    regs, stack = {"sp": 0x100000}, {}
    for line in text.splitlines():
        match = re.match(r"([0-9a-f]+): [0-9a-f]+\s+(\S+)\s*(.*)", line)
        if not match:
            continue
        pc, op, args = int(match[1], 16), match[2], match[3].split(" <")[0]
        if pc == call:
            base = regs.get("x3")
            return [stack.get(base + 8*i) for i in range(count)] if base is not None else []
        if op == "adrp":
            m = re.match(r"(x\d+), (0x[0-9a-f]+)", args)
            if m:
                regs[m[1]] = int(m[2], 16)
        elif op in ("add", "sub"):
            m = re.fullmatch(r"(x\d+), (x\d+|sp), #(0x[0-9a-f]+)", args)
            if m:
                value = regs.get(m[2])
                regs[m[1]] = None if value is None else value + (1 if op == "add" else -1)*int(m[3], 16)
        elif op == "mov":
            m = re.fullmatch(r"(x\d+), (x\d+|sp)", args)
            if m:
                regs[m[1]] = regs.get(m[2])
        elif op in ("str", "ldr", "stp", "ldp"):
            m = re.fullmatch(r"(x\d+)(?:, (x\d+))?, \[sp(?:, #(0x[0-9a-f]+))?\]", args)
            if m:
                address = regs["sp"] + int(m[3] or "0", 16)
                for index, register in enumerate((m[1], m[2])):
                    if register:
                        if op.startswith("st"):
                            stack[address + 8*index] = regs.get(register)
                        else:
                            regs[register] = stack.get(address + 8*index)
        elif op == "bl":
            for index in range(19):
                regs.pop(f"x{index}", None)
    raise ValueError("missing constructor call")


SELECTORS = {
    "window-24": (0x1006b4ae0, 0x1006b4ef8, 3, 0x1006c0568, 0x1006c85e4),
    "window-30": (0x1006b4ae0, 0x1006b51a0, 3, 0x1006c066c, 0x1006c85e4),
    "window-59": (0x1006b55e4, 0x1006b5998, 16, 0x1006c09b0, 0x1006c895c),
}
REFRESH_WORDS = {"window-24": 0x39409101, "window-30": 0x3940c101, "window-59": 0x39416501}


def build(executable):
    data = executable.read_bytes()
    image = Image(data)
    selectors = {}
    for field, (start, call, count, refresh, handler) in SELECTORS.items():
        if int.from_bytes(extract(data, refresh, 4), "little") != REFRESH_WORDS[field]:
            raise ValueError(f"unexpected native refresh load for {field}")
        count_word = int.from_bytes(extract(data, call - (8 if field == "window-59" else 12), 4), "little")
        expected_count = 0x32000fe4 if field == "window-59" else 0x321f03e4
        branch = int.from_bytes(extract(data, call, 4), "little")
        target = call + ((((branch & 0x03ffffff) ^ 0x02000000) - 0x02000000) * 4)
        if count_word != expected_count or branch >> 26 != 0b100101 or target != 0x10068b410:
            raise ValueError(f"unexpected native menu call for {field}")
        addresses = pointers(executable, start, call, count)
        if len(addresses) != count or any(address is None for address in addresses):
            raise ValueError(f"unresolved native menu for {field}")
        labels = [image.literal(address) for address in addresses]
        expected = [str(i*50) for i in range(1, 17)] if field == "window-59" else ["8", "16", "32"]
        if labels != expected:
            raise ValueError(f"unexpected native menu for {field}: {labels}")
        selectors[field] = {"constructor_call": hex(call), "refresh_load": hex(refresh),
                            "handler": hex(handler), "labels": labels,
                            "handler_sha256": hashlib.sha256(extract(data, handler, 0x100)).hexdigest(),
                            "literals": [hex(address) for address in addresses],
                            "constructor_sha256": hashlib.sha256(
                                extract(data, start, call + 4 - start)).hexdigest()}
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "selectors": selectors,
            "scope": "Native menu choices and refresh loads. Column labels and physical meaning remain unknown."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable), indent=2) + "\n"
    if args.check:
        if args.output.read_text() != result:
            raise SystemExit("Layout selector evidence is stale")
    else:
        args.output.write_text(result)
