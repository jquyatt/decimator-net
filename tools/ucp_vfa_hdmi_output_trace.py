"""Record pinned UCP HDMI constructor, refresh and callback evidence."""
import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_kpa_format_trace import Image
from decimator_net import fleet

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/evidence/ucp306-vfa-hdmi-output-trace-v1.json"
RANGES = {
    "construct": (0x1006b28b4, 0x1006b2c90),
    "flags": (0x1006bbfb8, 0x1006bc114),
    "refresh": (0x1006bc5cc, 0x1006bcc4c),
    "type_handler": (0x1006c16a4, 0x1006c1820),
    "source_handler": (0x1006c1820, 0x1006c19e4),
}


def generate(image):
    labels = [image.literal(address) for address in
              (0x100823ecc, 0x100823f1c, 0x100823f7c, 0x100823fdc,
               0x10082403c, 0x10082409c, 0x1008240fc)]
    models = {}
    for prefix in sorted(fleet.VFA):
        models[prefix] = ("per-output" if prefix in fleet.VFA_HDMI_OUTPUTS else
                          "hidden" if prefix in ("OAA", "OBA") else "global")
    return {
        "schema_version": 1,
        "scope": "Static UCP 3.0.6 ARM evidence. Hardware and firmware gates remain unverified.",
        "ranges": {key: {"start": hex(start), "end_exclusive": hex(end),
                         "sha256": hashlib.sha256(image.read(start, end-start)).hexdigest()}
                   for key, (start, end) in RANGES.items()},
        "type_labels": labels,
        "type_label_parts": [image.literal(0x100823e7c), image.literal(0x100823eac)],
        "source_labels": [image.literal(a) for a in
                          (0x1008241dc, 0x1008241fc, 0x10082421c, 0x10082423c)],
        "source_label_suffix": image.literal(0x10082415c),
        "models": models,
        "semantics": {
            "per_output": "Flag 0x53 is set for four outputs, variant 1. Type uses bits 3–5 at 0x20+i; source uses bits 0–2.",
            "type_write": "Stock retains low 3 bits and writes selected type in bits 3–5 as one byte. Upper two bits are cleared.",
            "source_write": "Stock retains bits 3–5 and writes source 0–4 as one byte. Upper two bits are cleared.",
            "global_write": "Stock writes the selected low three bits at 0x30 as one byte.",
            "refresh": "Type is clamped to 6 for display; fixture reports unrecognized values as unknown.",
            "fixture": "Offline edits preserve all bits outside the selected mask.",
            "source_label": "The fifth source is the multiview fallback. Its displayed label is unconfirmed.",
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(generate(Image(args.executable.read_bytes())), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("HDMI output trace is stale")
    else:
        OUTPUT.write_text(result)
