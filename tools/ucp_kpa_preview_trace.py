"""Recover the local KPA preview selector menus from the pinned constructor."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

from tools.ucp_converter_menus import constructor_arrays
from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import extract, EXECUTABLE_SHA256


def refresh_labels(executable, image):
    """Read the literal additions in the two native refresh branches."""
    text = subprocess.check_output([
        "xcrun", "llvm-objdump", "--disassemble", "--start-address=0x1006d7460",
        "--stop-address=0x1006d8678", str(executable)], text=True)
    page = address = None
    additions = []
    for line in text.splitlines():
        match = re.match(r"([0-9a-f]+): [0-9a-f]+\s+(\S+)\s*(.*)", line)
        if not match:
            continue
        pc, op, args = int(match[1], 16), match[2], match[3]
        if op == "adrp" and (m := re.match(r"x9, (0x[0-9a-f]+)", args)):
            page = int(m[1], 16)
        elif op == "add" and (m := re.fullmatch(r"x9, x9, #(0x[0-9a-f]+)", args)):
            address = page + int(m[1], 16)
        elif op == "add" and args == "x1, x9, #0xc":
            additions.append((pc, image.literal(address + 12)))
    common = [(pc, label) for pc, label in additions if pc < 0x1006d75cc]
    # Three HD labels are passed in saved registers x19..x21.
    hd = ["HD 1280x720 (16:9)", "HD/3G 1920x1080 (16:9)", "HD/3G 2048x1080 (256:135)"]
    def branch(start, end):
        return [label for pc, label in additions if start <= pc < end]
    def with_hd(labels):
        return labels[:6] + hd + labels[6:]
    initial = [label for _, label in common]
    full = with_hd(initial + branch(0x1006d7c08, 0x1006d84d0))
    compact = with_hd(initial + branch(0x1006d75cc, 0x1006d7c08)
                      + branch(0x1006d84c8, 0x1006d84d0))
    output = with_hd(branch(0x1006d8500, 0x1006d8628)
                     + branch(0x1006d8634, 0x1006d8678))
    return full, compact, output


def build(executable):
    data = executable.read_bytes()
    image = Image(data)
    arrays = constructor_arrays(executable, 0x1006d10cc, 0x1006d16a0,
                                {0x1006d158c: 72, 0x1006d1670: 11})
    controls = {}
    for field, site, label, callback in (
            ("output-mode-preview-input", 0x1006d158c, "Output Mode / Input", 0x1006e4ae8),
            ("output-mode-preview-output", 0x1006d1670, "Output Mode / Output", 0x1006e4b08)):
        pointers = arrays[site]
        controls[field] = {
            "label": label, "site": hex(site), "callback": hex(callback),
            "callback_sha256": hashlib.sha256(extract(data, callback, 0x1c)).hexdigest(),
            "items": [{"value": str(i), "label": image.literal(p), "literal": hex(p)}
                      for i, p in enumerate(pointers)],
        }
    full, compact, output = refresh_labels(executable, image)
    for field, labels in (("output-mode-preview-input", full),
                          ("output-mode-preview-output", output)):
        expected = [item["label"] for item in controls[field]["items"]]
        if labels != expected:
            raise ValueError("refresh labels differ from constructor")
    if len(compact) != 54:
        raise ValueError("unexpected compact preview menu")
    geometry = {}
    for name, base, labels in (("full", 0x10082a1d0, full),
                               ("compact", 0x10082a650, compact)):
        records = []
        for i, label in enumerate(labels):
            width, height, numerator, denominator = struct.unpack("<4I", image.read(base + 16*i, 16))
            match = re.search(r"(\d+)x(\d+) \((\d+):(\d+)\)", label)
            if not match:
                raise ValueError("unrecognized preview label")
            w, h, n, d = map(int, match.groups())
            records.append({"width": width, "height": height, "aspect": [numerator, denominator],
                            "label_matches": (w, h) == (width, height) and n*denominator == d*numerator})
        geometry[name] = records
    ratios = [list(struct.unpack("<2I", image.read(0x10082a9b0 + 8*i, 8))) for i in range(28)]
    if ratios[0] != [1, 1] or any(not n or not d for n, d in ratios):
        raise ValueError("invalid native preview aspect table")
    jump_base = 0x1006dc1cc
    targets = [jump_base + struct.unpack("<i", image.read(jump_base + i * 4, 4))[0]
               for i in range(8)]
    if targets != [0x1006d8fb8, 0x1006d8fb8, 0x1006d8fc8, 0x1006d8fd8,
                   0x1006d8fe8, 0x1006d8fa8, 0x1006d8fa8, 0x1006d8fa8]:
        raise ValueError("unexpected preview variant dispatch")
    return {"schema_version": 3, "executable_sha256": EXECUTABLE_SHA256,
            "constructor_sha256": hashlib.sha256(extract(data, 0x1006d10cc, 0x5d4)).hexdigest(),
            "geometry_helper": "0x1006e272c", "controls": controls,
            "refresh": {"entry": "0x1006d6738", "variant_dispatch": "0x1006d8ee8",
                        "compact_variants": [5, 6, 7], "compact_prefixes": ["CLD", "CLE", "CLF"],
                        "full_variants": [0, 1],
                        "compact_input_labels": compact, "compact_output_labels": output[:9],
                        "geometry_tables": geometry,
                        "input_aspect_ratios": ratios, "aspect_table_address": "0x10082a9b0",
                        "geometry_helper_sha256": hashlib.sha256(extract(data, 0x1006e272c, 0xaf4)).hexdigest(),
                        "rounding": "0x10004acdc calls _llrint; default rounding is nearest, ties to even",
                        "refresh_sha256": hashlib.sha256(extract(data, 0x1006d7460, 0x1218)).hexdigest()},
            "scope": "Local preview selectors. Initial stock selection and physical rendering are unknown."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(args.executable), indent=2) + "\n"
    if args.check:
        if args.output.read_text() != result:
            raise SystemExit("KPA preview evidence is stale")
    else:
        args.output.write_text(result)
