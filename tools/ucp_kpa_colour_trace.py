"""Check native colour handler masks and write addresses in the pinned UCP image."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from tools.ucp_native_slice import EXECUTABLE_SHA256, extract

# Handler entry points and expected wire fields, independently transcribed from ARM64.
HANDLERS = {
    "sdi-input-3g-colour": (0x6e97d4, 0x20, 2),
    "sdi-input-3g-colour-use-always": (0x6e98fc, 0x20, 0x20),
    "sdi-input-6g-colour": (0x6e9a20, 0x20, 4),
    "sdi-input-6g-colour-use-always": (0x6e9b48, 0x20, 0x40),
    "hdmi-input-3g-colour": (0x6e9c6c, 0x21, 1),
    "hdmi-input-3g-colour-use-always": (0x6e9d94, 0x21, 0x10),
    "hdmi-input-6g-colour": (0x6e9eb8, 0x21, 2),
    "hdmi-input-6g-colour-use-always": (0x6e9fe0, 0x21, 0x20),
    "hdmi-input-vesa-colour": (0x6ea104, 0x21, 0x0c),
    "hdmi-input-vesa-colour-use-always": (0x6ea24c, 0x21, 0x40),
    "sdi-output-3g-colour": (0x6ea370, 0x70, 1),
    "sdi-output-6g-colour": (0x6ea498, 0x70, 2),
    "hdmi-output-3g-colour": (0x6ea5c0, 0x71, 1),
    "hdmi-output-6g-colour": (0x6ea6e8, 0x71, 2),
    "tpg-3g-colour": (0x6eaa60, 0x72, 1),
    "tpg-6g-colour": (0x6eab88, 0x72, 2),
}


def build(executable):
    data = executable.read_bytes()
    base = 0x100000000
    start, end = base + 0x6e97d4, base + 0x6eacb0
    code = extract(data, start, end - start)
    disassembly = subprocess.check_output([
        "xcrun", "llvm-objdump", "--disassemble", f"--start-address={start:#x}",
        f"--stop-address={end:#x}", str(executable)], text=True)
    instructions = {}
    for line in disassembly.splitlines():
        match = re.match(r"([0-9a-f]+): [0-9a-f]+\s+(\S+)\s*(.*)", line)
        if match:
            instructions[int(match[1], 16)] = (match[2], match[3].split(" <")[0].split(";")[0].strip())
    result = {}
    ordered = sorted(HANDLERS.items(), key=lambda item: item[1][0])
    for index, (name, (entry, address, mask)) in enumerate(ordered):
        lo = base + entry
        hi = base + ordered[index + 1][1][0] if index + 1 < len(ordered) else end
        region = [(pc, *instruction) for pc, instruction in instructions.items() if lo <= pc < hi]
        first_write = next((pc for pc, op, args in region
                            if op == "bl" and args == "0x10068eec8"), None)
        if first_write is None:
            raise ValueError(f"missing native write for {name}")
        region = [(pc, op, args) for pc, op, args in region if pc <= first_write]
        clears = [(pc, int(args.split("#")[1], 16)) for pc, op, args in region
                  if op == "and" and re.fullmatch(r"w8, w8, #0xffffff[0-9a-f]{2}", args)]
        if len(clears) != 1 or ((~clears[0][1]) & 255) != mask:
            raise ValueError(f"unexpected native clear mask for {name}: {clears}")
        writes = [pc for pc, op, args in region if op == "bl" and args == "0x10068eec8"]
        if len(writes) != 1 or writes[0] <= clears[0][0]:
            raise ValueError(f"unexpected native write for {name}")
        addresses = []
        for pc, op, args in region:
            if not clears[0][0] < pc < writes[0]:
                continue
            match = re.fullmatch(r"w3, (?:wzr, )?#(0x[0-9a-f]+)", args)
            if op in ("mov", "orr") and match:
                addresses.append(int(match[1], 16))
        if addresses != [address]:
            raise ValueError(f"unexpected native write address for {name}: {addresses}")
        segment = code[lo-start:writes[0]+4-start]
        result[name] = {"handler": hex(lo), "clear_instruction": hex(clears[0][0]),
                        "write_call": hex(writes[0]), "address": address, "mask": mask,
                        "handler_through_write_sha256": hashlib.sha256(segment).hexdigest()}
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "scope": "Static ARM64 clear masks and single-byte write addresses; hardware unverified.",
            "handlers": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = json.dumps(build(args.executable), indent=2) + "\n"
    if args.check:
        if args.output.read_text() != output:
            raise SystemExit("Colour handler evidence is stale")
    else:
        args.output.write_text(output)
