"""Export the recovered UCP construction sites and write evidence by model."""
import argparse
import json
from pathlib import Path
from decimator_net.variants import VFA



VFA_REPEATS = (
    (0x6b4750, 0x6b49d4), (0x6b4da8, 0x6b4ef8), (0x6b5304, 0x6b542c),
    (0x6b5e90, 0x6b5ecc), (0x6b6158, 0x6b62fc),
    (0x6b6788, 0x6b694c), (0x6b7990, 0x6b7fac), (0x6b82a8, 0x6b8348),
)

# These controls edit the layout buffer. The Layouts Write action programs SPI.
VFA_TALLY_LAYOUT_SITES = {
    0x6b5344: "tally-x-offset", 0x6b53b8: "tally-y-offset", 0x6b542c: "tally-size-code",
}
VFA_PRESET_SITES = {
    0x6b7ae4: "anamorphic", 0x6b7b44: "letterbox", 0x6b7ba4: "pillarbox",
}

# The first six window sliders share Enter handling and edit the layout buffer.
VFA_WINDOW_LAYOUT_SITES = {
    0x6b4790: ("x", 0, 0),
    0x6b4804: ("y", 0x16, 0x16),
    0x6b4878: ("width", None, None),
    0x6b48ec: ("height", None, None),
    0x6b4960: ("border-x", 0x1ad, 0x1da),
    0x6b49d4: ("border-y", 0x1b8, 0x1e5),
}

VFA_ACTION_SITES = {
    0x6b5f60: ("umd-all", "on", 0x6c8c34),
    0x6b5fbc: ("umd-all", "off", 0x6c8c34),
    **{pc: (f"graticule-all-{aspect}", value, 0x6cabfc)
       for pcs, value in (((0x6b7280, 0x6b72d8, 0x6b7328), "on"),
                          ((0x6b7370, 0x6b73b8, 0x6b7400), "off"))
       for pc, aspect in zip(pcs, ("anamorphic", "letterbox", "pillarbox"), strict=True)},
    **{pc: (f"flip-all-{axis}", value, 0x6cc360)
       for pc, axis, value in ((0x6b8074, "horizontal", "on"), (0x6b80c0, "vertical", "on"),
                               (0x6b8120, "horizontal", "off"), (0x6b8164, "vertical", "off"))},
}

# Shared callbacks established from the VFA constructor and handler bodies.
VFA_CALLBACKS = {
    0x6b5ecc: 0x6c8bf0, 0x6b6190: 0x6c8eb8, 0x6b6204: 0x6c90d8,
    0x6b6280: 0x6c921c, 0x6b6818: 0x6ca020, 0x6b694c: 0x6ca020,
    0x6b70c0: 0x6ca958, 0x6b7184: 0x6cab34,
    0x6b79d4: 0x6cb8b4, 0x6b7a30: 0x6cb8b4, 0x6b7a8c: 0x6cb8b4,
    0x6b7ae4: 0x6cbed0, 0x6b7b44: 0x6cbed0, 0x6b7ba4: 0x6cbed0,
    0x6b82ec: 0x6cc680, 0x6b8348: 0x6cc680,
    **{pc: 0x6cc1b4 for pc in range(0x6b7c10, 0x6b7fac + 1, 0x84)},
}
VFA_CALLBACKS.update({pc: handler for pc, (_, _, handler) in VFA_ACTION_SITES.items()})

# Several original inventory links point inside a handler at its write call.
# Retain those call sites for write evidence and use function entries for callbacks.
# Entries were checked against the Ghidra function boundaries and constructor assignments.
VFA_WRITE_SITES = dict(VFA_CALLBACKS)
_VFA_ENTRY = {
    0x6c8bf0: 0x6c8ad8, 0x6c8eb8: 0x6c8d90, 0x6c90d8: 0x6c8f8c,
    0x6c921c: 0x6c9130, 0x6ca020: 0x6c9df4, 0x6ca958: 0x6ca884,
    0x6cab34: 0x6caa60, 0x6cb8b4: 0x6cb758, 0x6cbed0: 0x6cb8f4,
    0x6cc1b4: 0x6cc018, 0x6cc680: 0x6cc51c,
}
VFA_CALLBACKS = {pc: _VFA_ENTRY.get(address, address)
                 for pc, address in VFA_CALLBACKS.items()}

VFA_LAYOUT_PANEL_SITES = {
    0x6b5a88: ("layout-show-border", "Show Border", 0x6c80a8, "preview", ()),
    0x6b5ae4: ("layout-show-aspect", "Show Aspect", 0x6c80e8, "preview", ()),
    0x6b5bbc: ("layout-show-input-aspect", "Show Input Aspect", 0x6c80c8, "preview", ("HD", "SD")),
    0x6b5c9c: ("layout-default-sd-output-aspect", "Default SD Output Aspect", 0x6c8108,
               "preset parameter", ("4:3", "16:9")),
    0x6b5d58: ("layout-default-gap-size", "Default Gap Size", 0x6c8128, "preset parameter", ()),
    0x6b5db4: ("layout-reset-all", "Reset All", 0x6c8148, "destructive command", ()),
}

# Constructor assignments in 0x1006b1e24 identify these controls even
# when the instruction tracer cannot follow their stored callback pointers.
VFA_NATIVE_SITES = {
    **{pc: item[2] for pc, item in VFA_LAYOUT_PANEL_SITES.items()},
    0x6b6b24: 0x6ca060, 0x6b6be4: 0x6ca194, 0x6b6c90: 0x6ca2c8,
    0x6b6dac: 0x6ca3ec, 0x6b6e7c: 0x6ca500, 0x6b6f34: 0x6ca614,
    0x6b7010: 0x6ca72c,
    0x6b84d4: 0x6cc6c0, 0x6b858c: 0x6cc7c4, 0x6b87d4: 0x6cc8c8,
    0x6b8930: 0x6cc9fc, 0x6b8a8c: 0x6ccb30, 0x6b8be8: 0x6ccc64,
    0x6b8d44: 0x6ccd98, 0x6b8ea0: 0x6ccecc, 0x6b8ffc: 0x6cd000,
    0x6b9158: 0x6cd134,
    0x6b9564: 0x6ce6f8, 0x6b961c: 0x6ce7fc, 0x6b96b0: 0x6ce900,
    0x6b9778: 0x6cea14, 0x6b9810: 0x6ceb18,
    0x6b2d4c: 0x6c19ec,  # Loop 1 to 2 Output Enable
    0x6b2e2c: 0x6c1b14,  # Loop 3 to 4 Output Enable
    0x6b6418: 0x6c934c,  # UMD Justify
    0x6b91e8: 0x6cd268,  # GPI Configuration
    0x6b6478: 0x6c9450,  # Test Receive / Transmit (hidden command)
    0x6b2ee8: 0x6c1c3c,  # Test Pattern Enable
    0x6b32e0: 0x6c1d60,  # Test Pattern
    0x6b33c0: 0x6c1e74,  # Test Audio
    0x6b3490: 0x6c1f7c,  # 3G-SDI Output Format
    0x6b3584: 0x6c2094,  # Output Select
    0x6b361c: 0x6c21b8,  # Multi-Viewer Output Format
    0x6b36b4: 0x6c2304,  # Multi-Viewer Number of Windows
    0x6b39b0: 0x6c240c,  # Multi-Viewer Layout
    0x6b3a48: 0x6c2510,  # Multi-Viewer Audio Source
    0x6b3b00: 0x6c261c,  # Multi-Viewer Reference
    0x6b3b94: 0x6c276c,  # Full Screen is Scaled
    0x6b3c54: 0x6c2890,  # On Screen Input Format Enable
    0x6b3cfc: 0x6c2994,  # On Screen Audio Source ID
    0x6b3d94: 0x6c2aa4,  # Apply Tally to
    0x6b3e60: 0x6c2be0,  # Tally Transparency
}

# The two converter panels share the same register layout for these fields.
CONVERTER_GRATICULE_SITES = {}
for sites, calls in (
    ((0x699990, 0x699a24, 0x699ab8, 0x699e6c, 0x69a27c, 0x69a39c, 0x69a4e0,
      0x699f08, 0x699fc4, 0x69a080, 0x69a13c, 0x69a57c, 0x69a638, 0x69a6f4, 0x69a7b0),
     (0x6a349c, 0x6a35c4, 0x6a36ec, 0x6a3fbc, 0x6a48d0, 0x6a4a08, 0x6a4b4c,
      0x6a4190, 0x6a4578, 0x6a4384, 0x6a476c, 0x6a4d20, 0x6a5108, 0x6a4f14, 0x6a52fc)),
    ((0x6d3130, 0x6d31c4, 0x6d3258, 0x6d3620, 0x6d3a40, 0x6d3b70, 0x6d3cc8,
      0x6d36bc, 0x6d3778, 0x6d3834, 0x6d38f0, 0x6d3d64, 0x6d3e20, 0x6d3edc, 0x6d3f98),
     (0x6e6f54, 0x6e707c, 0x6e71a4, 0x6e7a74, 0x6e8388, 0x6e84c0, 0x6e8604,
      0x6e7c48, 0x6e8030, 0x6e7e3c, 0x6e8224, 0x6e87d8, 0x6e8bc0, 0x6e89cc, 0x6e8db4)),
):
    fields = (
        ("safe-action-enable", 0x50, 1), ("safe-title-enable", 0x55, 1),
        ("centre-cross-enable", 0x5a, 1), ("safe-action-colour", 0x50, 0x3e),
        ("centre-cross-colour", 0x5a, 0x3e), ("outside-safe-action-colour", 0x5b, 0x1f),
        ("safe-title-colour", 0x55, 0x3e),
        *((f"safe-action-{axis}", 0x51+offset, 255) for axis, offset in
          (("x-start", 0), ("x-end", 2), ("y-start", 1), ("y-end", 3))),
        *((f"safe-title-{axis}", 0x56+offset, 255) for axis, offset in
          (("x-start", 0), ("x-end", 2), ("y-start", 1), ("y-end", 3))),
    )
    for site, call, field in zip(sites, calls, fields, strict=True):
        CONVERTER_GRATICULE_SITES[site] = (field, call)

CONVERTER_PRESET_SITES = {
    site: (preset, calls)
    for sites, calls in (
        ((0x699b50, 0x699ba0, 0x699be8), (0x6a383c, 0x6a38fc)),
        ((0x6d32f0, 0x6d3340, 0x6d3388), (0x6e72f4, 0x6e73b4)),
    )
    for site, preset in zip(sites, ("anamorphic", "letterbox", "pillarbox"), strict=True)
}

CONVERTER_PANEL_SITES = {}
for sites, calls in (
    ((0x698dfc, 0x698e90, 0x698f24, 0x698fb8, 0x69908c, 0x699154, 0x69921c, 0x6992b0,
      0x6993b8, 0x699470, 0x699510, 0x6995d8, 0x69967c, 0x699738, 0x6997f0, 0x6998ac),
     (0x6a1f98, 0x6a20c0, 0x6a21e8, 0x6a2310, 0x6a2424, 0x6a2558, 0x6a268c, 0x6a27ac,
      0x6a28c0, 0x6a29d8, 0x6a2af0, 0x6a2c08, 0x6a2d54, 0x6a2f30, 0x6a3124, 0x6a32e8)),
    ((0x6d2598, 0x6d262c, 0x6d26c0, 0x6d2754, 0x6d282c, 0x6d28f4, 0x6d29bc, 0x6d2a50,
      0x6d2b58, 0x6d2c10, 0x6d2cb0, 0x6d2d78, 0x6d2e1c, 0x6d2ed8, 0x6d2f90, 0x6d304c),
     (0x6e5a50, 0x6e5b78, 0x6e5ca0, 0x6e5dc8, 0x6e5edc, 0x6e6010, 0x6e6144, 0x6e6264,
      0x6e6378, 0x6e6490, 0x6e65a8, 0x6e66c0, 0x6e680c, 0x6e69e8, 0x6e6bdc, 0x6e6da0)),
):
    fields = [
        *((f"meter-group-{i+1}", 0x60, 1 << i) for i in range(4)),
        ("meter-style", 0x61, 7), ("meter-combination", 0x61, 0x18),
        ("meter-transparency", 0x61, 0x60), ("meter-show-scale", 0x61, 0x80),
        ("meter-scale", 0x62, 7), ("meter-bar-ballistics", 0x62, 0x18),
        ("meter-float-ballistics", 0x62, 0x60), ("meter-reference-level", 0x64, 0x30),
        ("meter-yellow-start", 0x65, 255), ("meter-green-start", 0x66, 255),
        ("meter-thickness", 0x64, 15), ("meter-margin", 0x63, 255),
    ]
    for site, call, field in zip(sites, calls, fields, strict=True):
        CONVERTER_PANEL_SITES[site] = (field, call)

for sites, calls in (
    ((0x69a89c, 0x69a9bc, 0x69aadc, 0x69ab74, 0x69ac68, 0x69ad88, 0x69aea8, 0x69af84, 0x69702c),
     (0x6a5434, 0x6a5564, 0x6a5698, 0x6a5854, 0x6a5978, 0x6a5aa8, 0x6a5bdc, 0x6a5ce4, 0x69fccc)),
    ((0x6d4088, 0x6d41b8, 0x6d42e8, 0x6d4380, 0x6d4474, 0x6d45a4, 0x6d46d4, 0x6d47b0, 0x6cfef0),
     (0x6e8eec, 0x6e901c, 0x6e9150, 0x6e930c, 0x6e9430, 0x6e9560, 0x6e9694, 0x6e979c, 0x6e18b4)),
):
    fields = (
        ("text-overlay-enable", 0x45, 1), ("overlay-foreground", 0x46, 31),
        ("overlay-background", 0x47, 31), ("overlay-text", 0xc0, 16),
        ("input-format", 0x40, 3), ("format-foreground", 0x41, 31),
        ("format-background", 0x42, 31), ("no-signal-foreground", 0x43, 7),
        ("no-signal-background", 0x44, 7),
    )
    for site, call, field in zip(sites, calls, fields, strict=True):
        CONVERTER_PANEL_SITES[site] = (field, call)


def candidate_visible(pc, variant, prefix):
    if variant["family"] != "VFA":
        return True
    if pc in (0x6b3d60, 0x6b3d94) and not variant.get("tally_targets"):
        return False
    if 0x6b94b0 <= pc <= 0x6b961c and not variant.get("panel_timers"):
        return False
    if 0x6b2eb8 <= pc <= 0x6b33c0 and not variant.get("test_pattern"):
        return False
    if pc in (0x6b3424, 0x6b3490) and not variant.get("output_3g"):
        return False
    if pc == 0x6b91e8 and not vfa_gpi_menu_size(prefix):
        return False
    return True


def vfa_gpi_menu_size(prefix):
    """Constructor flags 0x54/55/50 expose two entries, 0x51 three."""
    count, variant, _ = VFA[prefix]
    if count == 16 and variant == 0:
        return 3
    if count == 12 or (count == 4 and variant in (0, 2)):
        return 2
    return 0


def inventory(evidence):
    sites = {}
    for row in evidence["controls"]:
        pc = row["pc"]
        calls = []
        addresses = row.get("calls", [])
        source = "handler"
        if row["family"] == "VFA" and pc in VFA_CALLBACKS:
            addresses = [VFA_WRITE_SITES[pc]]
            source = "shared-callback"
        if row["family"] in ("CPA", "KPA") and pc in CONVERTER_GRATICULE_SITES:
            addresses = [CONVERTER_GRATICULE_SITES[pc][1]]
            source = "shared-callback"
        if row["family"] in ("CPA", "KPA") and pc in CONVERTER_PRESET_SITES:
            addresses = CONVERTER_PRESET_SITES[pc][1]
            source = "shared-callback"
        if row["family"] in ("CPA", "KPA") and pc in CONVERTER_PANEL_SITES:
            addresses = [CONVERTER_PANEL_SITES[pc][1]]
            source = "shared-callback"
        for address in addresses:
            register, length = evidence["writes"].get(address, ["", ""])
            expression, size = evidence["expressions"].get(address, [None, None])
            calls.append({"address": hex(2**32 + address),
                          "register": register or expression or None,
                          "length": length or size or None, "link": source})
        entry = {key: row[key] for key in ("family", "tab", "kind", "text", "options")}
        handler = (VFA_CALLBACKS.get(pc) or VFA_NATIVE_SITES.get(pc)
                   if row["family"] == "VFA" else row.get("handler"))
        entry["handler"] = hex(2**32 + handler) if handler else None
        entry["writes"] = calls
        if row["family"] == "VFA" and pc == 0x6b3d94:
            entry["field"] = "tally-target"
        if row["family"] == "VFA" and pc in VFA_TALLY_LAYOUT_SITES:
            entry["layout_field"] = VFA_TALLY_LAYOUT_SITES[pc]
            entry["layout_writer"] = "0x1006a6d10"
        if row["family"] in ("CPA", "KPA") and pc in CONVERTER_GRATICULE_SITES:
            entry["field"] = CONVERTER_GRATICULE_SITES[pc][0][0]
        if row["family"] in ("CPA", "KPA") and pc in CONVERTER_PRESET_SITES:
            entry["action"] = {"name": "graticule-preset", "value": CONVERTER_PRESET_SITES[pc][0]}
        if row["family"] in ("CPA", "KPA") and pc in CONVERTER_PANEL_SITES:
            entry["field"] = CONVERTER_PANEL_SITES[pc][0][0]
        entry["repeat"] = ("model-capacity" if row["family"] == "VFA" and
                           any(lo <= pc <= hi for lo, hi in VFA_REPEATS) else "once-or-unresolved")
        if "limits" in row:
            entry["limits"] = row["limits"]
        sites[pc] = entry
    models = {}
    for prefix, variant in evidence["variants"].items():
        selected = [pc for pc in variant["sites"] if candidate_visible(pc, variant, prefix)
                    and not (sites[pc]["tab"] == "Flip" and variant["family"] == "VFA"
                             and not variant.get("window_flip"))
                    and not (sites[pc]["tab"] == "A.M." and prefix in ("MPA", "MPB"))]
        interactive = [sites[pc] for pc in selected if sites[pc]["kind"] != "Label"]
        models[prefix] = {
            "model": variant["model"], "family": variant["family"], "args": variant["args"],
            "dispatch": hex(2**32 + variant["call"]),
            "sites": [hex(2**32 + pc) for pc in selected],
            "counts": {"construction_sites": len(selected), "interactive_sites": len(interactive),
                       "interactive_with_write_evidence": sum(bool(s["writes"]) for s in interactive),
                       "interactive_without_write_evidence": sum(not s["writes"] for s in interactive)},
        }
        if variant["family"] == "VFA":
            labels = list(variant.get("tally_targets", ()))
            mask = variant.get("tally_mask", 0)
            models[prefix]["tally_target"] = {
                "address": 0x57, "mask": mask,
                "handler": "0x1006c2aa4" if labels else None,
                "options": [{"label": label, "index": i, "code": i & mask}
                            for i, label in enumerate(labels)],
                "writable": bool(labels) and len(labels) <= mask + 1,
            }
    return {
        "scope": "UCP ARM executable SHA-256 e8f0e1834360defb9ad6702f333d5f9cddbb9aff21627b702222d2025c7ba900",
        "limitations": [
            "Sites are constructor calls, not a count of instantiated controls.",
            "Visibility follows recovered rules and may include hidden controls.",
            "A missing direct write may be indirect, shared, read-only or unresolved.",
            "Register expressions are static candidates. Hardware behavior is unverified.",
            "Repeat markers cover identified VFA loops only.",
        ],
        "models": models, "sites": {hex(2**32 + pc): site for pc, site in sites.items()},
    }


def vfa_instances(pc, count):
    """Resolve known repeated VFA controls into per-row register candidates."""
    geometry = list(range(0x6b7c10, 0x6b7fac + 1, 0x84))
    rows = []
    for w in range(count):
        row = {"row": w + 1}
        if pc in VFA_WINDOW_LAYOUT_SITES:
            name, four, other = VFA_WINDOW_LAYOUT_SITES[pc]
            row.update(name=f"window-{w+1}-layout-{name}",
                       layout_bit_offset=four if count == 4 else other,
                       width=11 if four is not None else None, record_offset=128*w,
                       layout_writer="0x1006a6d10", refresh="0x1006bfc38",
                       handler="0x1006c85a4")
            if name in ("width", "height"):
                row["encoding"] = ("right = x + width - 1" if name == "width"
                                   else "bottom = y + height - 1")
            if name in ("x", "y"):
                row["dependent_bit_offset"] = 11 if name == "x" else 33
                row["encoding"] = ("preserve width; right = x + width - 1" if name == "x"
                                   else "preserve height; bottom = y + height - 1")
        elif pc == 0x6b5ecc:
            row.update(name=f"window-{w+1}-source", address=0x38+w//2, mask=15 << (4*(w%2)))
        elif pc == 0x6b6190:
            row.update(name=f"window-{w+1}-umd", address=0x63+w//8, mask=1 << (w%8))
        elif pc == 0x6b6204:
            row.update(name=f"window-{w+1}-text", address=0x100+16*w, length=16)
        elif pc == 0x6b6280:
            row.update(name=f"window-{w+1}-tsl", address=0x40+w, mask=127)
        elif pc in (0x6b79d4, 0x6b7a30, 0x6b7a8c):
            aspect = (0x6b79d4, 0x6b7a30, 0x6b7a8c).index(pc)
            label = ("anamorphic", "letterbox", "pillarbox")[aspect]
            row.update(name=f"window-{w+1}-graticule-{label}",
                       address=0x69+2*aspect+w//8, mask=1 << (w%8))
        elif pc in VFA_PRESET_SITES:
            row.update(name=f"window-{w+1}-graticule-preset", value=VFA_PRESET_SITES[pc],
                       address=0x80+8*w, length=8, semantics="buffered geometry write")
        elif pc in geometry:
            offset = geometry.index(pc)
            coordinate = ("x-start", "y-start", "x-end", "y-end")[offset%4]
            row.update(name=f"window-{w+1}-graticule-{1+offset//4}-{coordinate}",
                       address=0x80+8*w+offset, mask=255)
        elif pc in (0x6b82ec, 0x6b8348):
            axis = "horizontal" if pc == 0x6b82ec else "vertical"
            row.update(name=f"window-{w+1}-flip-{axis}",
                       address=(0x0a if pc == 0x6b82ec else 0x0c)+w//8, mask=1 << (w%8))
        elif pc in (0x6b6818, 0x6b694c):
            side = "left" if pc == 0x6b6818 else "right"
            packed = count in (4, 16)
            shift = (4*(w%2) + 2*(side == "right")) if packed else 4*(side == "right")
            row.update(name=f"window-{w+1}-meter-{side}",
                       address=0x70+(w//2 if packed else w), mask=(3 if packed else 15) << shift)
        else:
            return []
        rows.append(row)
    return rows


def model_instances(data, prefix):
    model = data["models"][prefix]
    results = []
    for address in model["sites"]:
        pc = int(address, 16) - 2**32
        if model["family"] == "VFA":
            if pc in VFA_ACTION_SITES:
                name, value, handler = VFA_ACTION_SITES[pc]
                results.append({"site": address, "name": name, "value": value,
                                "handler": hex(2**32 + handler), "buffer_length": 2})
            if pc == 0x6b3d94 and model.get("tally_target", {}).get("options"):
                results.append({"site": address, "name": "tally-target", **model["tally_target"]})
            if pc in VFA_TALLY_LAYOUT_SITES:
                name = VFA_TALLY_LAYOUT_SITES[pc]
                offset = (0x1f3 if model["args"][0] == 4 else 0x220)
                offset += {"tally-x-offset": 0, "tally-y-offset": 11, "tally-size-code": 22}[name]
                for w in range(model["args"][0]):
                    results.append({"site": address, "name": f"window-{w+1}-{name}",
                                    "layout_bit_offset": offset, "width": 6 if name.endswith("code") else 11,
                                    "record_offset": 128*w})
            for instance in vfa_instances(pc, model["args"][0]):
                results.append({"site": address, **instance})
        elif pc in CONVERTER_GRATICULE_SITES:
            (name, register, mask), _ = CONVERTER_GRATICULE_SITES[pc]
            results.append({"site": address, "name": name, "address": register, "mask": mask})
        elif pc in CONVERTER_PRESET_SITES:
            results.append({"site": address, "name": "graticule-preset",
                            "value": CONVERTER_PRESET_SITES[pc][0],
                            "blocks": [{"address": 0x51, "length": 4}, {"address": 0x56, "length": 4}]})
        elif pc in CONVERTER_PANEL_SITES:
            (name, register, mask), _ = CONVERTER_PANEL_SITES[pc]
            results.append({"site": address, "name": name, "address": register,
                            "length" if name == "overlay-text" else "mask": mask})
    return results


def main():
    from ucp_form import build_evidence

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path, help="UCP executable or exported inventory JSON")
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", help="export resolved repeated controls for one serial prefix")
    args = parser.parse_args()
    data = (json.loads(args.executable.read_text()) if args.executable.suffix == ".json"
            else inventory(build_evidence(args.executable)))
    if args.model:
        if args.model not in data["models"]:
            parser.error("unknown serial prefix")
        data = model_instances(data, args.model)
    args.output.write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
