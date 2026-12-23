"""Model-aware web presentation built on the shared UCP catalog and fixture rows."""

import re
from functools import lru_cache
from . import fleet
from .ucp_fixture import control_rows, display_catalog

TABS = ("Status", "Control", "Scaling", "Aspect", "Colour", "Audio", "Audio Meters",
        "M.V.", "Routing", "A.M.", "Meters", "Grat.", "Graticules", "Flip",
        "UMDs", "Text Overlays", "Colours", "Layouts", "Setup")

@lru_cache(maxsize=32)
def catalog(prefix):
    return display_catalog().get(prefix, {})

def tab_for(prefix, row):
    name = row["field"]
    entry = catalog(prefix).get(name)
    if entry:
        return entry["tab"]
    if name.startswith(("layout-", "layout-window-")):
        return "Layouts"
    if name.startswith(("preview-", "output-mode-preview-")) or name == "aspect-preview":
        return "Aspect"
    if name.startswith(("status-", "identity-")) or name in {"custom-name", "firmware-version"}:
        return "Status"
    if name.startswith("tally-"):
        return catalog(prefix).get("tally-target", {}).get("tab", "Control")
    if name.startswith("graticule-"):
        return "Grat." if prefix in fleet.VFA else "Graticules"
    if name.startswith("meter-") or re.fullmatch(r"window-\d+-meter-.*", name):
        return "Meters" if prefix in fleet.VFA else "Audio Meters"
    if name.startswith("window-") and "-graticule-" in name:
        return "Grat."
    label = row.get("label", "").split(" · ", 1)[0]
    return label if label in TABS else "Control"

def web_panel(device, *, editable=False, hardware_beta=False):
    prefix = device["serial"][:3]
    controls = device.get("configuration", {}).get("ucp_controls", [])
    present = {row["field"] for row in controls}
    controls = [dict(row, tab=tab_for(prefix, row),
                     editable=bool(row.get("editable") and ((editable and row.get("fixture_testable")) or
                                       (hardware_beta and row.get("live_testable")))))
                for row in controls]
    for name, entry in catalog(prefix).items():
        if name not in present:
            controls.append(dict(field=name, label=entry.get("display_label") or entry.get("label") or name,
                                 tab=entry["tab"], value=None, type="text", editable=False,
                                 fixture_testable=False, options=[], unavailable=True))
    tabs = {"Status", *(row["tab"] for row in controls)}
    return {"tabs": [tab for tab in TABS if tab in tabs],
            "rows": controls, "mode": "fixture" if editable else "hardware-beta" if hardware_beta else "read-only",
            "scope": "Mapped catalog controls only; absent or ambiguous controls are read-only.",
            "prefix": prefix}

def fixture_status(session):
    snapshot = session.status()
    snapshot["sampled_at"] = snapshot["devices"][0]["observed_at"] if snapshot["devices"] else None
    snapshot["discovery_error"] = None
    for device in snapshot["devices"]:
        device["web_ucp"] = web_panel(device, editable=True)
    return snapshot

def live_device(row, sampled_at, *, hardware_beta=False):
    readable = row["status"] == "read"
    raw = bytes.fromhex(row["raw_registers_hex"]) if readable else None
    if readable and hardware_beta:
        from .live_control import live_rows
        controls = live_rows(row["serial"], raw, row.get("register_version"))
    else:
        controls = [dict(r, editable=False, fixture_testable=False)
                    for r in control_rows(row["serial"][:3], raw)] if readable else []
    config = {"ucp_live": bool(readable and hardware_beta), "ucp_controls": controls}
    device = {"serial": row["serial"], "model": row["model"], "online": readable,
              "observed_at": sampled_at if readable else None,
              "last_seen_at": sampled_at if readable else None,
              "firmware": row.get("register_version"), "register_version": row.get("register_version"),
              "configuration": config, "error": row.get("error") or (
                  "USB identity detected; register reads are not supported for this prefix."
                  if not readable else None),
              "fleet_status": row["status"], "inputs": row.get("inputs")}
    device["web_ucp"] = web_panel(device, hardware_beta=bool(readable and hardware_beta))
    return device
