"""Record the pinned native layout aspect selector evidence."""
import argparse
import hashlib
import json
from pathlib import Path

from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import EXECUTABLE_SHA256
from decimator_net.layout import layout_fields

OUTPUT = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-vfa-layout-aspects-v1.json"
RANGES = {
    "construct": (0x1006b4a64, 0x1006b4c68),
    "refresh": (0x1006c0424, 0x1006c046c),
    "collect": (0x1006bf7e0, 0x1006bfc38),
    "callback": (0x1006c8428, 0x1006c85a4),
    "serialize": (0x1006a6d10, 0x1006a951c),
    "window_controls": (0x1006b4d34, 0x1006b51f8),
    "size_control": (0x1006b55e4, 0x1006b59ec),
}

# Runtime offsets and callbacks are taken from the constructor stores and
# 0x1006bf7e0. Their visible column headings remain unresolved.
UNLABELED = {
    0x1006b4de8: ("window-1c", 0x1006c85a4),
    0x1006b4e64: ("window-20", 0x1006c85a4),
    0x1006b4ef8: ("window-24", 0x1006c85e4),
    0x1006b5090: ("window-28", 0x1006c85a4),
    0x1006b510c: ("window-2c", 0x1006c85a4),
    0x1006b51a0: ("window-30", 0x1006c85e4),
    0x1006b5844: ("window-54", 0x1006c891c),
    0x1006b5998: ("window-59", 0x1006c895c),
}
CALLBACK_ADR = {
    0x1006b4de8: 0x1006b4e10, 0x1006b4e64: 0x1006b4e8c,
    0x1006b4ef8: 0x1006b4d34, 0x1006b5090: 0x1006b50b8,
    0x1006b510c: 0x1006b5134, 0x1006b51a0: 0x1006b4d34,
    0x1006b5844: 0x1006b55e4, 0x1006b5998: 0x1006b55ec,
}


def generate(image):
    return {
        "schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
        "ranges": {name: {"start": hex(start), "end_exclusive": hex(end),
                           "sha256": hashlib.sha256(image.read(start, end-start)).hexdigest()}
                   for name, (start, end) in RANGES.items()},
        "labels": [image.literal(a) for a in
                   (0x10082606c, 0x10082609c, 0x1008260cc, 0x1008260ec, 0x10082610c)],
        "fields": [
            {"site": "0x1006b4ba8", "field": "window-10", "bits": [0x2c, 2],
             "refresh_read": "0x1006c0440", "options": ["16:9", "FILL"]},
            {"site": "0x1006b4c10", "field": "window-11", "bits": [0x2e, 2],
             "refresh_read": "0x1006c0464", "options": ["16:9", "FILL", "4:3"]}],
        "unlabeled": [
            {"site": hex(site), "field": field, "handler": hex(handler),
             "callback_adr": hex(CALLBACK_ADR[site]),
             "bits_four": list(layout_fields(4)[field]),
             "bits_other": list(layout_fields(6)[field]),
             "label": None, "editable": False}
            for site, (field, handler) in UNLABELED.items()],
        "size_options": [image.literal(0x1008261fc + 0x20*i) for i in range(16)],
        "scope": "Stock collects combo indices into runtime offsets 0x10 and 0x11. "
                 "The callback validates and copies 0x5c runtime bytes per window. "
                 "The fixture edits only the selected serialized bits. No device writes.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(generate(Image(args.executable.read_bytes())), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("layout aspect trace is stale")
    else:
        OUTPUT.write_text(result)
