"""Check the VFA output layout selector against the pinned UCP evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from decimator_net.layout_catalog import SLOTS
from tools.ucp_audio_routing_trace import branch_target, register_immediate
from tools.ucp_kpa_format_trace import Image
from tools.ucp_native_slice import EXECUTABLE_SHA256

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "docs/evidence/ucp306-control-inventory.json"
SELECTORS = ROOT / "docs/evidence/ucp306-layout-selectors.json"
OUTPUT = ROOT / "docs/evidence/ucp306-vfa-layout-menu-v1.json"
HANDLER = 0x1006c240c
WRITE_CALL = 0x1006c24d8


def build(image):
    inventory = json.loads(INVENTORY.read_text())["sites"]
    selector = json.loads(SELECTORS.read_text())["selectors"]["slot"]
    labels = [f"{i+1} - {label}" for i, label in enumerate(SLOTS)]
    for site in ("0x1006b39b0", "0x1006b4140"):
        if inventory[site]["options"] != labels:
            raise ValueError("layout menu differs between native panels")
    if selector != labels or inventory["0x1006b39b0"]["handler"] != hex(HANDLER):
        raise ValueError("unexpected layout selector evidence")
    code = struct.unpack("<4I", image.read(WRITE_CALL - 12, 16))
    if (code[0] != 0x91000fe2 or register_immediate(code[1]) != 0x36
            or code[2] != 0x320003e4 or branch_target(WRITE_CALL, code[3]) != 0x10068eec8
            or struct.unpack("<3I", image.read(0x1006c249c, 12))[:2] != (0x12001009, 0x39000fe9)):
        raise ValueError("unexpected native layout write arguments")
    return {"schema_version": 1, "executable_sha256": EXECUTABLE_SHA256,
            "handler": hex(HANDLER), "handler_sha256": hashlib.sha256(image.read(HANDLER, 0x104)).hexdigest(),
            "write_call": hex(WRITE_CALL), "register": 0x36, "mask": 31, "length": 1,
            "stock_write": "Full byte containing the selected index masked to five bits. Upper bits are zero.",
            "fixture_write": "Preserves upper three bits. Physical behavior of those bits is unverified.",
            "menu_sites": ["0x1006b39b0", "0x1006b4140"],
            "inventory_sha256": hashlib.sha256(INVENTORY.read_bytes()).hexdigest(),
            "selector_evidence_sha256": hashlib.sha256(SELECTORS.read_bytes()).hexdigest(),
            "items": [{"label": label, "value": str(i+1), "code": i} for i, label in enumerate(labels)],
            "scope": "Output selector register only. Layout payloads and SPI writes are outside this mapping."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(Image(args.executable.read_bytes())), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("VFA layout menu evidence is stale")
    else:
        OUTPUT.write_text(result)
