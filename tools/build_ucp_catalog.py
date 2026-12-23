"""Build the Companion display catalog from the pinned UCP evidence ledger."""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/evidence/ucp306-parity-v1.json"
OUTPUT = ROOT / "src/decimator_net/ucp_catalog.json"


def catalog(ledger):
    models = {}
    for prefix, model in ledger["models"].items():
        fields = {}
        conflicting = set()
        for site in model["sites"]:
            name, field = site["control"], site["field"]
            if name == "auto-save":
                fields[name] = {"label": site["label"], "tab": site["tab"],
                                "site": site["site"], "options": {}}
                continue
            if site["tab"] == "Status" and site["kind"] == "Edit" and site["label"] == "Firmware Version":
                fields["firmware-version"] = {"label": site["label"], "tab": site["tab"],
                                              "site": site["site"], "options": {}}
            if name == "tally-target" and field:
                # The selector is populated dynamically. Its native instance
                # records retain labels even for the read-only OBA alias.
                instances = field.get("instances", [])
                if instances:
                    labels = {item["label"].lower().replace(" ", "-"): item["label"]
                              for item in instances[0]["options"]}
                    fields[name] = {"label": site["label"], "tab": site["tab"],
                                    "site": site["site"], "options": labels}
                    continue
            if name in ("hdmi-input-type", "genlock-input-status") and prefix in ("KPA", "KPB"):
                fields[name] = {"label": site["label"], "tab": site["tab"],
                                "site": site["site"], "options": {}}
            if site["tab"] == "Status" and site["kind"] == "Edit" and site["label"] in (
                    "SDI Input Status", "HDMI Input Status"):
                key = "sdi-input-status" if site["label"] == "SDI Input Status" else "hdmi-input-status"
                fields[key] = {"label": site["label"], "tab": "Status", "site": site["site"], "options": {}}
            if not name or not field or site["offline_edit_disabled"]:
                continue
            label = site["label"]
            choices = field.get("choices", {})
            menu = site.get("traced_menu") or {}
            labels = {item["value"]: item["label"] for item in menu.get("items", [])
                      if item["value"] in choices and choices[item["value"]] == item["code"]}
            # Pattern labels are explicitly numbered in the stock menu.
            if name in ("test-pattern", "converter-test-pattern"):
                options = site["menu_options"]
                keys = list(choices)
                if len(keys) == len(options) and all(
                        option.startswith(f"{index}. ") for index, option in enumerate(options, 1)):
                    labels = dict(zip(keys, options, strict=True))
            if name not in fields:
                fields[name] = {"label": label or None, "tab": site["tab"],
                                "site": site["site"], "options": labels}
            elif label and fields[name]["label"] not in (None, label):
                # Multiple buttons can share a field. Keep the field name when
                # their individual labels do not identify the whole control.
                fields[name]["label"] = None
                conflicting.add(name)
            elif label and fields[name]["label"] is None and name not in conflicting:
                fields[name]["label"] = label
        # Repeated window widgets have one constructor site and a separate
        # register instance per window. Keep the site provenance for every
        # instance. Contextual names are kept separate from literal UI labels.
        preset_sites = json.loads((ROOT / "docs/evidence/ucp306-vfa-graticule-presets.json").read_text())["constructor"]["sites"]
        preset_values = {"0x1006b7ae4": "anamorphic", "0x1006b7b44": "letterbox",
                         "0x1006b7ba4": "pillarbox"}
        for site in model["sites"]:
            for instance in (site.get("field") or {}).get("instances", []):
                name = instance.get("name", "")
                match = re.fullmatch(r"window-(\d+)-graticule-(.+)", name)
                if not match:
                    continue
                window, field = match.groups()
                entry = fields.setdefault(name, {
                    "label": None, "tab": site["tab"], "site": site["site"],
                    "options": {}, "sites": [],
                    "display_label": f"Window {window} · Graticule · {field.replace('-', ' ').title()}",
                    "label_basis": "contextual field name",
                })
                if "sites" not in entry:
                    entry["sites"] = []
                    entry["label"] = None
                    entry["display_label"] = f"Window {window} · Graticule · {field.replace('-', ' ').title()}"
                    entry["label_basis"] = "contextual field name"
                if site["site"] not in entry["sites"]:
                    entry["sites"].append(site["site"])
                if site["site"] in preset_values:
                    entry["options"][preset_values[site["site"]]] = preset_sites[site["site"]]
                    entry["display_label"] = f"Window {window} · Graticule preset"
                    entry["label_basis"] = "native radio labels; window association from constructor"
        # The stock constructor creates four output controls in a loop.
        for kind in ("type", "source"):
            first = fields.get(f"hdmi-1-{kind}")
            if first:
                for index in range(2, 5):
                    fields[f"hdmi-{index}-{kind}"] = {
                        **first, "label": (f"HDMI Output {index} Type" if kind == "type"
                                          else f"{index} Source")}
        models[prefix] = fields
    return {"schema_version": 1, "executable_sha256": ledger["executable_sha256"],
            "scope": "Static UCP labels and matched menu values. Hardware unverified.", "models": models}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(catalog(json.loads(SOURCE.read_text())), separators=(",", ":")) + "\n"
    if args.check:
        if OUTPUT.read_text() != result:
            raise SystemExit("UCP catalog is stale")
    else:
        OUTPUT.write_text(result)
