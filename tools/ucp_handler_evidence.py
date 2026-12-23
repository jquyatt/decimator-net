"""Index local Ghidra C output for the handlers in the UCP site inventory."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from ucp_coverage import (CONVERTER_GRATICULE_SITES, CONVERTER_PANEL_SITES,
                          VFA_CALLBACKS, VFA_NATIVE_SITES, VFA_WINDOW_LAYOUT_SITES)

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "docs/evidence/ucp306-control-inventory.json"
OUTPUT = ROOT / "docs/evidence/ucp306-handler-semantics.json"


def handlers(inventory):
    result = {}
    for address, site in inventory["sites"].items():
        pc = int(address, 16) - 2**32
        handler = site.get("handler")
        if pc in VFA_WINDOW_LAYOUT_SITES:
            handler = "0x1006c85a4"
        if pc in VFA_CALLBACKS:
            handler = hex(2**32 + VFA_CALLBACKS[pc])
        if pc in VFA_NATIVE_SITES:
            handler = hex(2**32 + VFA_NATIVE_SITES[pc])
        for table in (CONVERTER_GRATICULE_SITES, CONVERTER_PANEL_SITES):
            if pc in table:
                handler = hex(2**32 + table[pc][1])
        if handler:
            result[handler] = True
    return sorted(result)


def extract(directory, inventory):
    result = {}
    for address in handlers(inventory):
        path = directory / (address[2:] + ".c")
        if not path.exists():
            result[address] = {"available": False}
            continue
        source = path.read_text()
        calls = []
        for match in re.finditer(r"FUN_10068eec8\(([^;]+)\);", source):
            before = source[:match.start()].splitlines()
            # Preserve nearby assignments for review. These are decompiler
            # expressions, so mask candidates are never treated as proof alone.
            assignments = [line.strip() for line in before[-24:]
                           if re.search(r"\blocal_[0-9a-f]+\s*=", line)]
            calls.append({"arguments": " ".join(match[1].split()),
                          "preceding_assignments": assignments[-6:]})
        result[address] = {"available": True, "decompilation_sha256":
                           hashlib.sha256(source.encode()).hexdigest(), "writes": calls}
    return {"scope": inventory["scope"], "source": "Ghidra C decompilation of pinned ARM executable",
            "limitations": "Assignments are nearby static expressions and may require control-flow review.",
            "handlers": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory containing 100*.c files")
    args = parser.parse_args()
    OUTPUT.write_text(json.dumps(extract(args.directory, json.loads(INVENTORY.read_text())),
                                 indent=2) + "\n")


if __name__ == "__main__":
    main()
