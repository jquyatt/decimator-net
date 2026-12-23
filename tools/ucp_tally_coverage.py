"""Generate the offline tally selector map for the pinned UCP executable."""
import argparse
import json
from pathlib import Path

from decimator_net import fleet
from decimator_net.variants import tally_targets

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/evidence/ucp306-tally-targets-v1.json"


def build():
    models = {}
    for prefix, model in fleet.MODELS.items():
        labels, mask = tally_targets(prefix) if prefix in fleet.VFA else ((), 0)
        options = [{"label": label, "index": index, "code": index & mask,
                    "stock_refresh_index": (index & mask) & 1,
                    "stock_refresh_label": labels[(index & mask) & 1],
                    "stock_refresh_matches": index == ((index & mask) & 1)}
                   for index, label in enumerate(labels)]
        alias = len({item["code"] for item in options}) < len(options)
        models[prefix] = {
            "model": model, "label": "Apply Tally to" if labels else None,
            "status": ("ambiguous" if alias else "static-only") if labels else "not-present",
            "address": 0x57 if labels else None, "mask": mask if labels else None,
            "options": options, "offline_editable": bool(labels) and not alias,
            "firmware_gate": "unverified" if labels else None,
            "hardware_evidence": "none",
        }
    return {
        "schema_version": 1,
        "executable_sha256": "e8f0e1834360defb9ad6702f333d5f9cddbb9aff21627b702222d2025c7ba900",
        "constructor": "0x1006b3d94",
        "menu": {"routine": "0x1006b9dc0", "labels": ["0x100828320", "0x100828340", "0x100828380"],
                 "rule": "Border and Tally Boxes are always added for a visible selector. Outside Safe Action is omitted when panel flag 0x54 or 0x55 is set."},
        "refresh": {"routine": "0x1006bbe84", "mask_read": "0x1006bd17c",
                    "semantics": "Stock refresh selects register 0x57 bit 0 when visible and idle; bit 1 is discarded.",
                    "trace": "ucp306-tally-refresh-v1.json"},
        "write": {"handler": "0x1006c2aa4", "semantics": "Stock writes the masked menu index as a full byte.",
                  "offline_semantics": "Preserve bits outside the mask in the fixture."},
        "refresh_projection": "Stock refresh uses bit 0. A successful write of index 2 can display Border on a later refresh. The raw register and fixture selection remain separate.",
        "mask_rule": "Mask 1 when any panel flag at 0x54, 0x55 or 0x57 is set; otherwise 3.",
        "visibility_gates": {
            "evidence": "ucp306-tally-menu-gates-v1.json",
            "rule": "At least one of 0x54, 0x55, 0x53, 0x57 and at least one of 0x54, 0x55, 0x4f, 0x50, 0x51 must be set.",
            "short_menu": "When 0x54 or 0x55 is set, omit Outside Safe Action.",
        },
        "scope": "Static UCP menu mapping. Physical behavior and firmware gates remain unverified.",
        "models": models,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(build(), indent=2) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("Tally coverage is stale")
    else:
        OUTPUT.write_text(result)
