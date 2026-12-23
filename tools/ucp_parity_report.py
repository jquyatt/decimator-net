"""Generate the offline UCP parity ledger from the pinned constructor inventory."""
import argparse
import json
from pathlib import Path

from decimator_net import fleet
from decimator_net.layout import layout_fields
from decimator_net.layout_catalog import MODES as LAYOUT_MODES, SLOTS as LAYOUT_SLOTS
from ucp_layout_unlabeled_trace import WIDGETS, LABELS
from ucp_vfa_layout_aspect_trace import UNLABELED as VFA_UNLABELED_LAYOUT
from decimator_net.variants import multiview_format_menu
from ucp_coverage import (model_instances, CONVERTER_GRATICULE_SITES,
                          CONVERTER_PANEL_SITES, VFA_CALLBACKS, VFA_NATIVE_SITES, VFA_WINDOW_LAYOUT_SITES,
                          VFA_LAYOUT_PANEL_SITES,
                          VFA_ACTION_SITES, vfa_gpi_menu_size)
import re

ROOT = Path(__file__).resolve().parents[1]
CONVERTER_GRATICULE_TRACE = json.loads((ROOT / "docs/evidence/ucp306-converter-graticule-v1.json").read_text())
KPA_COLOUR_TRACE = json.loads(
    (ROOT / "docs/evidence/ucp306-kpa-colour-handlers-v1.json").read_text()
)["handlers"]

# Radio buttons in the All graticule panel share a buffered writer.
VFA_ALL_GRATICULE_SELECTORS = {
    0x6b7464: ("graticule-all-select-anamorphic", "All\nAnamorphic", 0x826cf0),
    0x6b74d0: ("graticule-all-select-letterbox", "All\n16:9 LB on 4:3", 0x826d20),
    0x6b7534: ("graticule-all-select-pillarbox", "All\n4:3 PB on 16:9", 0x826d60),
}
VFA_LAYOUT_CONTROLS = {
    0x6b3f3c: ("layout-mode", "Mode", "0x1006c5548"),
    0x6b3fd4: ("layout-windows", "Windows", "0x1006c5548"),
    0x6b4140: ("layout-slot", "Layout", "0x1006c5548"),
    0x6b4190: ("layout-read", "Read", "0x1006c5548"),
    0x6b41e0: ("layout-write", "Write", "0x1006c56e0"),
    0x6b423c: ("layout-default", "Default", "0x1006c5884"),
}


def layout_selector_menu(prefix, name):
    if name == "layout-mode":
        items = [{"label": label, "value": str(i), "code": i} for i, label in enumerate(LAYOUT_MODES)]
    elif name == "layout-windows":
        items = [{"label": str(i), "value": str(i), "code": i-1} for i in range(1, fleet.VFA[prefix][0]+1)]
    elif name == "layout-slot":
        items = [{"label": f"{i+1} - {label}", "value": str(i), "code": i}
                 for i, label in enumerate(LAYOUT_SLOTS)]
    else:
        return None
    return {"routine": "0x1006b1e24", "items": items}
INVENTORY = ROOT / "docs/evidence/ucp306-control-inventory.json"
OUTPUT = ROOT / "docs/evidence/ucp306-parity-v1.json"
SUMMARY = ROOT / "docs/ucp-parity.md"
HANDLERS = ROOT / "docs/evidence/ucp306-handler-semantics.json"
CONVERTER_MENUS = json.loads((ROOT / "docs/evidence/ucp306-converter-menus-v1.json").read_text())["menus"]
TEST_PATTERNS = json.loads((ROOT / "docs/evidence/ucp306-test-patterns-v1.json").read_text())["panels"]
TEST_AUDIO = json.loads((ROOT / "docs/evidence/ucp306-test-audio-v1.json").read_text())["panels"]
LAYOUT_UNLABELED_MENUS = json.loads(
    (ROOT / "docs/evidence/ucp306-layout-selectors-unlabeled-v1.json").read_text())["selectors"]
HX_METER_EVIDENCE = ROOT / "docs/evidence/hx-audio-meter-register-mapping-2026-11-17.json"

# Event handlers recovered from the ARM constructor assignments.
CPA_HANDLERS = dict(zip(
    "69f49c 69f5d4 69f70c 69f810 69f93c 69faa8 69fc00 69fd04 69fe1c 6a0034 6a013c 6a0244 6a034c 6a0454 6a055c 6a0670 6a07d8 6a09ec 6a0b10 6a0c34 6a0d5c 6a0e60 6a0f68".split(),
    "sdi-output hdmi-output converter-hdmi-type scaler-source scaler-reference overlay-target no-signal-background output-3g-b output-loop converter-format sd-to-sd-aspect sd-to-hd-aspect hd-to-sd-aspect hd-to-hd-aspect recognise-psf horizontal-filter motion-detect flip-horizontal flip-vertical converter-test-enable converter-test-pattern sdi-test-audio hdmi-test-audio".split(), strict=True))
KPA_HANDLERS = dict(zip(
    "6e0df8 6e0f30 6e1068 6e116c 6e1294 6e13fc 6e1544 6e1690 6e17e8 6e18ec 6e1a04 6e1b18 6e1c20 6e1d44 6e1eac 6e20c0 6e21e4 6e2308 6e2418 6e251c 6e2624 6e4698 6e47a4 6e48b0 6e49cc".split(),
    "sdi-output hdmi-output converter-hdmi-type scaler-source scaler-reference genlock genlock-source overlay-target no-signal-background output-3g-b output-loop converter-format recognise-psf horizontal-filter motion-detect flip-horizontal flip-vertical converter-test-enable converter-test-pattern sdi-test-audio hdmi-test-audio sd-input-aspect sd-output-aspect input-image-aspect output-image-aspect".split(), strict=True))
VFA_HANDLERS = dict(zip(
    "6c16a4 6c19ec 6c1b14 6c1c3c 6c1d60 6c1e74 6c1f7c 6c2094 6c21b8 6c2304 6c240c 6c2510 6c261c 6c276c 6c2890 6c2994 6c2aa4 6c2be0 6ca060 6ca194 6ca2c8 6ca3ec 6ca500 6ca614 6ca72c 6ca844 6caa20 6cc6c0 6cc7c4 6cc8c8 6cc9fc 6ccb30 6ccc64 6ccd98 6ccecc 6cd000 6cd134 6ce6f8 6ce7fc 6ce900 6cea14 6ceb18".split(),
    "hdmi-type loop-1-to-2 loop-3-to-4 test-pattern-enable test-pattern test-audio vfa-output-3g-b output multiview-format window-count layout multiview-audio multiview-reference fullscreen-scaled input-format audio-source-id tally-target tally-transparency meter-combination meter-transparency meter-show-scale meter-scale meter-bar-ballistics meter-float-ballistics meter-reference-level meter-yellow-start meter-green-start background-colour border-colour umd-foreground umd-background format-foreground format-background outside-safe-action-colour safe-action-colour safe-title-colour centre-cross-colour lcd-off-time return-to-status-time auto-save demo-cycle-type demo-cycle-time".split(), strict=True))

CPA_HANDLERS["69ff30"] = "lx-output-mode"
CPA_HANDLERS.update({"6a5d1c": "auto-save", "6a5e2c": "lcd-off-time",
                     "6a5f30": "return-to-status-time"})
for mapping, sdi, hdmi in (
    (CPA_HANDLERS, "6a1070 6a11a0 6a12d0 6a1400 6a1530 6a1660 6a1790 6a18c0",
     "6a19f0 6a1b20 6a1c50 6a1d80"),
    (KPA_HANDLERS, "6e4b28 6e4c58 6e4d88 6e4eb8 6e4fe8 6e5118 6e5248 6e5378",
     "6e54a8 6e55d8 6e5708 6e5838"),
):
    for output, handlers in (("sdi", sdi.split()), ("hdmi", hdmi.split())):
        mapping.update({handler: f"{output}-audio-pair-{i+1}" for i, handler in enumerate(handlers)})

KPA_HANDLERS.update(dict(zip(
    "6e97d4 6e9a20 6e9c6c 6e9eb8 6ea370 6ea498 6ea5c0 6ea6e8 6eaa60 6eab88 6ea810 6ea938".split(),
    "sdi-input-3g-colour sdi-input-6g-colour hdmi-input-3g-colour hdmi-input-6g-colour sdi-output-3g-colour sdi-output-6g-colour hdmi-output-3g-colour hdmi-output-6g-colour tpg-3g-colour tpg-6g-colour hdmi-rgb-range hdmi-ycbcr-range".split(),
    strict=True)))
KPA_HANDLERS.update({
    "6e98fc": "sdi-input-3g-colour-use-always",
    "6e9b48": "sdi-input-6g-colour-use-always",
    "6e9d94": "hdmi-input-3g-colour-use-always",
    "6e9fe0": "hdmi-input-6g-colour-use-always",
    "6ea104": "hdmi-input-vesa-colour",
    "6ea24c": "hdmi-input-vesa-colour-use-always",
    "6eacb0": "auto-save", "6eadc0": "lcd-off-time", "6eaec4": "return-to-status-time",
})
VFA_HANDLERS.update({"6c56e0": "layout-write", "6c5884": "layout-default",
                     "6ca884": "meter-yellow-start", "6caa60": "meter-green-start",
                     "6c934c": "umd-justify",
                     "6c19ec": "loop-1-to-2", "6c1b14": "loop-3-to-4",
                     "6c925c": "umd-test-transmit", "6c9450": "umd-test-receive-transmit",
                     "6cd268": "gpi-configuration", "6c1c3c": "test-pattern-enable",
                     "6c1d60": "test-pattern", "6c1e74": "test-audio",
                     "6c1f7c": "vfa-output-3g-b"})

PRIORITY = ("KPA", "KPB", "MQD", "CLA", "CLB", "CLC", "CLD", "CLE",
            "LXA", "LXB", "LXC", "LXD", "MQC")
REFRESH = "0x1006bfc38"
VFA_READ_MASKS = {
    0x6b3584: (0x31, 0x1f), 0x6b361c: (0x32, 0x1f),
    0x6b36b4: (0x35, 0x0f), 0x6b39b0: (0x36, 0x1f),
    0x6b3a48: (0x37, 0x0f), 0x6b3b00: (0x33, 0x07),
    0x6b3b94: (0x34, 0x01), 0x6b3c54: (0x50, 0x03),
    0x6b3cfc: (0x37, 0x30), 0x6b3d94: (0x57, 0x03),
    0x6b3e60: (0x6f, 0x03),
}
KPA_READ_MASKS = {
    "converter-format": (0x22, 0x3f), "sd-input-aspect": (0x23, 3),
    "sd-output-aspect": (0x24, 3), "input-image-aspect": (0x25, 0x1f),
    "output-image-aspect": (0x25, 0xe0),
    "sdi-input-3g-colour": (0x20, 2), "sdi-input-6g-colour": (0x20, 4),
    "sdi-input-3g-colour-use-always": (0x20, 0x20),
    "sdi-input-6g-colour-use-always": (0x20, 0x40),
    "hdmi-input-3g-colour": (0x21, 1), "hdmi-input-6g-colour": (0x21, 2),
    "hdmi-input-vesa-colour": (0x21, 0x0c),
    "hdmi-input-3g-colour-use-always": (0x21, 0x10),
    "hdmi-input-6g-colour-use-always": (0x21, 0x20),
    "hdmi-input-vesa-colour-use-always": (0x21, 0x40),
    "sdi-output-3g-colour": (0x70, 1), "sdi-output-6g-colour": (0x70, 2),
    "hdmi-output-3g-colour": (0x71, 1), "hdmi-output-6g-colour": (0x71, 2),
    "tpg-3g-colour": (0x72, 1), "tpg-6g-colour": (0x72, 2),
    "hdmi-rgb-range": (0x30, 0x10), "hdmi-ycbcr-range": (0x30, 0x20),
}
KPA_PREVIEW_SITES = {
    0x6d158c: ("output-mode-preview-input", "Output Mode / Input", "0x1006e4ae8"),
    0x6d1670: ("output-mode-preview-output", "Output Mode / Output", "0x1006e4b08"),
    0x6d1870: ("aspect-preview", "Preview", None),
}
KPA_CONTROL_LABELS = {
    0x6d0fd0: "SD Input Aspect", 0x6d102c: "SD Output Aspect",
    0x6d04cc: "Output Format",
}
VFA_LOOP_SITES = {
    0x6b2d4c: ("loop-1-to-2", "Loop 1 to 2 Ouput Enable", 1),
    0x6b2e2c: ("loop-3-to-4", "Loop 3 to 4 Ouput Enable", 2),
}
VFA_HDMI_SITES = {0x6b29f8: "type", 0x6b2be4: "source"}
VFA_LAYOUT_ASPECT_SITES = {
    0x6b4ba8: ("hd-in-aspect", "HD In Aspect", "window-10", ("16:9", "FILL")),
    0x6b4c10: ("sd-in-aspect", "SD In Aspect", "window-11", ("16:9", "FILL", "4:3")),
}


def layout_aspect_menu(item):
    return {"routine": "0x1006c8428", "items": [
        {"label": label, "value": str(code), "code": code}
        for code, label in enumerate(item[3])]}


def read_evidence(pc, prefix, name):
    if prefix in fleet.CONVERTER_GRATICULES and name == "overlay-text":
        return {"routine_candidate": "0x1006d8ee8" if prefix in fleet.KPA_FAMILY else "0x10069c2b4",
                "address": 0xc0, "length": 16, "field_verified": False,
                "scope": "candidate refresh path; text decoding unverified"}
    if prefix in fleet.VFA and name in ("layout-mode", "layout-windows", "layout-slot", "layout-read"):
        return {"routine_candidate": "0x1006c5548", "layout_reader": "0x1006a951c",
                "read_call": "0x1006a966c", "scope": "stock selected layout read",
                "field_verified": False}
    if pc == 0x6cf500 and prefix in fleet.KPA_FAMILY:
        return {"routine_candidate": "0x1006d8ee8", "address": 0x14, "mask": 0x0f,
                "format_address": 0x12, "status_address": 0x13, "gate": "native aspect != 0",
                "available": prefix in ("KPA", "KPB"),
                "field_verified": False, "scope": "native read-only input type display"}
    if prefix in ("KPA", "KPB") and name in ("sdi-input-status", "hdmi-input-status", "genlock-input-status"):
        offset = {"sdi-input-status": 0x10, "hdmi-input-status": 0x12, "genlock-input-status": 0x15}[name]
        return {"routine_candidate": "0x1006d8ee8", "formatter": "0x1006dc250",
                "address": offset, "length": 2, "field_verified": False,
                "scope": "native read-only format display"}
    if pc == 0x6b91e8 and prefix in fleet.VFA and vfa_gpi_menu_size(prefix):
        return {"routine_candidate": "0x1006bbe84", "address": 0x56,
                "mask": 3 if vfa_gpi_menu_size(prefix) == 3 else 1,
                "field_verified": False, "scope": "native register-to-control synchronization"}
    if prefix in fleet.AUDIO_ROUTING and name and re.fullmatch(r"(sdi|hdmi)-audio-pair-\d+", name):
        _, address, mask, _ = fleet.fields_for(prefix)[name]
        return {"routine_candidate": "0x1006d8ee8" if prefix in fleet.KPA_FAMILY else "0x10069c2b4",
                "address": address, "mask": mask, "field_verified": False,
                "scope": "native register-to-control synchronization"}
    if name == "auto-save" and prefix in fleet.AUTO_SAVE_REGISTERS:
        routine = ("0x1006bbe84" if prefix in fleet.VFA else
                   "0x1006d8ee8" if prefix in fleet.KPA_FAMILY else "0x10069c2b4")
        return {"routine_candidate": routine, "address": fleet.AUTO_SAVE_REGISTERS[prefix],
                "mask": 1, "field_verified": False, "trace": "ucp306-auto-save-v1.json",
                "scope": "Native cached bit projection. Physical persistence unverified."}
    if prefix in fleet.CPA_SCALERS | fleet.KPA_FAMILY and name in (
            "lcd-off-time", "return-to-status-time", "auto-save"):
        _, address, mask, _ = fleet.fields_for(prefix)[name]
        return {"routine_candidate": "0x1006d8ee8" if prefix in fleet.KPA_FAMILY else "0x10069c2b4",
                "address": address, "mask": mask, "field_verified": False,
                "scope": "native register-to-control synchronization"}
    if (pc in VFA_NATIVE_SITES or pc in VFA_CALLBACKS) and prefix in fleet.VFA and name in VFA_SETUP_FIELDS:
        _, address, mask, _ = fleet.fields_for(prefix)[name]
        if name == "demo-cycle-type":
            mask = 7
        return {"routine_candidate": "0x1006bbe84", "address": address, "mask": mask,
                "scope": "native register-to-control synchronization", "field_verified": False}
    if pc in VFA_LAYOUT_PANEL_SITES and prefix in fleet.VFA:
        return {"routine_candidate": None, "field_verified": False,
                "scope": "local UI state or layout generation; no device read in this callback"}
    if pc == 0x6b6418 and prefix in fleet.VFA_UMD_JUSTIFY:
        return {"routine_candidate": "0x1006bbe84", "address": 0x62, "mask": 3,
                "scope": "native register-to-control synchronization", "field_verified": False}
    if pc in VFA_LOOP_SITES and prefix in fleet.VFA_HDMI_OUTPUTS:
        return {"routine_candidate": "0x1006bbe84", "address": 0x24,
                "mask": VFA_LOOP_SITES[pc][2],
                "scope": "native register-to-control synchronization", "field_verified": False}
    if pc in VFA_READ_MASKS:
        address, mask = VFA_READ_MASKS[pc]
        if pc == 0x6b3d94:
            return {"routine_candidate": "0x1006bbe84", "read_site": "0x1006bd174",
                    "address": address, "mask": 1, "write_mask": fleet.tally_targets(prefix)[1],
                    "trace": "ucp306-tally-refresh-v1.json", "field_verified": False,
                    "scope": "Stock refresh projects bit 0 when visible and idle; may lose bit 1"}
        return {"routine_candidate": "0x1006bbe84", "address": address, "mask": mask,
                "scope": "native register-to-control synchronization", "field_verified": False}
    if prefix in fleet.KPA_FAMILY and name in KPA_READ_MASKS:
        address, mask = KPA_READ_MASKS[name]
        if name in ("hdmi-rgb-range", "hdmi-ycbcr-range"):
            return {"routine_candidate": "0x1006d8ee8", "read_site": "0x1006dac68" if mask == 0x10 else "0x1006dacd4",
                    "address": address, "mask": mask,
                    "scope": "native register-to-control synchronization", "field_verified": False}
        return {"routine_candidate": "0x1006d8ee8", "address": address, "mask": mask,
                "scope": "native register-to-control synchronization", "field_verified": False}
    return {"routine_candidate": REFRESH if pc in VFA_WINDOW_LAYOUT_SITES else None,
            "field_verified": False}


def layout_panel_menu(pc):
    _, _, _, _, options = VFA_LAYOUT_PANEL_SITES[pc]
    if options:
        return {"routine": "0x1006b1e24", "items": [
            {"label": label, "code": code} for code, label in enumerate(options)]}
    return None


def field_details(prefix, name):
    bulk = re.fullmatch(r"meter-pairs-(left|right)-all", name or "")
    if bulk and prefix in fleet.VFA_AUDIO_METERS:
        address, length = fleet.meter_buffer_span(prefix)
        maximum = fleet.meter_pair_field(prefix, 0, bulk[1])[2]
        return {"address": address, "length": length,
                "choices": {str(i): i for i in range(maximum + 1)},
                "handler": "0x1006c9534", "trace": "ucp306-vfa-meter-buffer-v1.json",
                "semantics": "Stock writes the full meter buffer. Fixture preserves the other side. "
                             "Mixed baselines cannot be restored by a bulk action."}
    if prefix in fleet.CONVERTER_GRATICULES and name == "overlay-text":
        return {"address": 0xc0, "length": 16, "trace": "ucp306-converter-text-v1.json",
                "semantics": "Stock sends a 16-byte buffer. The fixture accepts printable ASCII "
                             "with NUL padding. Stock character conversion remains unverified.",
                "stock_write": {"handler": "0x1006e91f0" if prefix in fleet.KPA_FAMILY else "0x1006a5738",
                                "helper": "0x10068eec8", "length": 16}}
    if prefix in fleet.VFA and name == "gpi-configuration" and vfa_gpi_menu_size(prefix):
        size = vfa_gpi_menu_size(prefix)
        return {"disabled": True, "address": 0x56, "mask": 3 if size == 3 else 1,
                "length": 1, "handler": "0x1006cd268", "trace": "ucp306-vfa-gpi-trace.json",
                "semantics": "stock writes the masked index as a full byte; electrical functions unverified"}
    if prefix in fleet.AUDIO_ROUTING and name and re.fullmatch(r"(sdi|hdmi)-audio-pair-\d+", name):
        _, address, mask, choices = fleet.fields_for(prefix)[name]
        return {"address": address, "mask": mask, "choices": choices,
                "trace": "ucp306-audio-routing-v1.json",
                "semantics": "Stock writes one changed byte retaining the paired nibble. "
                             "Fixture also preserves the other nibble."}
    if prefix in fleet.VFA and name in VFA_COLOUR_FIELDS and prefix in fleet.fields_for(prefix)[name][0]:
        _, address, mask, choices = fleet.fields_for(prefix)[name]
        return {"address": address, "mask": mask, "choices": choices,
                "semantics": "stock writes the encoded colour as a full byte; fixture preserves upper bits"}
    if prefix in fleet.VFA and name == "demo-cycle-type" and prefix in fleet.VFA_PANEL_TIMERS:
        _, address, mask, choices = fleet.fields_for(prefix)[name]
        return {"address": address, "mask": mask, "choices": choices,
                "semantics": "stock writes a full byte masked to two bits; fixture preserves upper bits"}
    if name == "umd-justify" and prefix in fleet.VFA_UMD_JUSTIFY:
        _, address, mask, choices = fleet.fields_for(prefix)[name]
        return {"address": address, "mask": mask, "choices": choices,
                "semantics": "stock writes the low two bits as a full byte; fixture preserves upper bits"}
    if name in ("loop-1-to-2", "loop-3-to-4") and prefix in fleet.VFA_HDMI_OUTPUTS:
        _, address, mask, choices = fleet.fields_for(prefix)[name]
        return {"address": address, "mask": mask, "choices": choices,
                "semantics": "stock writes a full byte retaining the other loop bit; fixture preserves upper bits"}
    if name == "auto-save" and prefix in fleet.AUTO_SAVE_REGISTERS:
        return {"disabled": True, "read_only": True, "address": fleet.AUTO_SAVE_REGISTERS[prefix],
                "mask": 1, "trace": "ucp306-auto-save-v1.json",
                "semantics": "Read bit 0. Stock writes a full Boolean byte and invokes a settings helper. "
                             "Persistence changes remain disabled."}
    if prefix in fleet.VFA and name in ("window-count", "multiview-audio"):
        _, address, mask, _ = fleet.fields_for(prefix)[name]
        return {"address": address, "mask": mask,
                "choices": {str(i+1): i for i in range(fleet.VFA[prefix][0])},
                "semantics": "write window index as a zero-based code"}
    if prefix in fleet.KPA_FAMILY and name in ("lcd-off-time", "return-to-status-time"):
        _, address, mask, choices = fleet.fields_for(prefix)[name]
        return {"address": address, "mask": mask, "choices": choices,
                "semantics": "stock writes the low three bits as a full byte; fixture preserves upper bits"}
    if prefix in fleet.KPA_FAMILY and name in ("sd-input-aspect", "sd-output-aspect"):
        _, address, mask, choices = fleet.fields_for(prefix)[name]
        return {"address": address, "mask": mask, "choices": choices,
                "semantics": "stock writes the low two bits as a full byte; fixture preserves upper bits"}
    if name and "-layout-" in name:
        return None
    if prefix in fleet.VFA and name == "umd-all":
        return {"address": 0x63, "length": 2, "active_mask": (1 << fleet.VFA[prefix][0])-1,
                "semantics": "UCP writes two bytes; fixture preserves inactive bits"}
    if prefix in fleet.VFA and name in ("layout-write", "layout-default", "umd-test-transmit",
                                        "umd-test-receive-transmit", "gpi-configuration"):
        return {"disabled": True, "semantics": {
            "layout-write": "persistent SPI programming",
            "layout-default": "replaces staged layout",
            "umd-test-transmit": "command write to 0x300 or 0x301, one-hot payload",
            "umd-test-receive-transmit": "command write to 0x302",
            "gpi-configuration": "register 0x56, mask 1 or 3 depending on revision",
        }[name]}
    if prefix in fleet.VFA and name and name.startswith(("graticule-all-", "flip-all-")):
        if name.startswith("graticule-all-"):
            aspect = name.removeprefix("graticule-all-")
            if aspect not in fleet.GRATICULE_ASPECTS:
                return None
            address = 0x69 + 2*fleet.GRATICULE_ASPECTS.index(aspect)
        else:
            if not fleet.has_window_flip(prefix):
                return None
            address = 0x0a if name.endswith("horizontal") else 0x0c
        return {"address": address, "length": 2, "active_mask": (1 << fleet.VFA[prefix][0])-1,
                "semantics": "buffered two-byte mask; preserve inactive bits in fixture"}
    if name == "converter-format" and prefix in fleet.SCALERS:
        _, address, mask, choices = fleet.fields_for(prefix)[name]
        legacy = prefix in fleet.KPA_FAMILY
        return {"address": address, "mask": mask, "choices": choices,
                "semantics": "Fixture preserves bits outside the field.",
                "stock_write": {"handler": "0x1006e1b18" if legacy else "0x1006a0034",
                                "address": address, "length": 1, "mask": mask,
                                "semantics": "Compare masked values and write the selected masked byte on change."},
                "trace": "ucp306-converter-format-write-v1.json"}
    if name in fleet.fields_for(prefix):
        allowed, address, mask, choices = fleet.fields_for(prefix)[name]
        if prefix not in allowed:
            return None
        return {"address": address, "mask": mask, "choices": choices,
                "semantics": "read-modify-write masked byte"}
    if name == "tally-target" and prefix in fleet.TALLY_FIELDS:
        address, mask, choices = fleet.TALLY_FIELDS[prefix]
        return {"address": address, "mask": mask, "choices": choices,
                "semantics": "fixture preserves bits outside the mask",
                "stock_write": {"handler": "0x1006c2aa4", "address": 0x57,
                                "length": 1, "mask": mask,
                                "semantics": "masked menu index written as a full byte"},
                "trace": "ucp306-tally-write-trace.json"}
    if name == "motion-detect" and prefix in fleet.SCALERS:
        return {"address": 0x27, "length": 2, "range": [0, 1023],
                "semantics": "preserve high six bits of first byte; write two bytes"}
    if name == "multiview-format" and prefix in fleet.VFA:
        return {"address": 0x32, "mask": 31,
                "choices": {label: code for code, label in fleet.multiview_formats(prefix)},
                "semantics": "read-modify-write masked byte"}
    if name == "output" and prefix in fleet.VFA:
        return {"address": 0x31, "mask": 31, "choices": {"multiview": 0, **{
            str(i+1): 2*i+1 for i in range(fleet.VFA[prefix][0])}},
            "semantics": "read-modify-write masked byte"}
    if name and name.startswith("window-") and prefix in fleet.VFA:
        # Resolve the same value validation as the offline command, including model gates.
        samples = (["off", "on"] + [str(i) for i in range(201)] + [""])
        for value in samples:
            try:
                address, mask, bits = fleet.window_field(prefix, name, value)
            except (ValueError, KeyError):
                continue
            return {"address": address, "mask": mask, "length": len(bits) if isinstance(bits, bytes) else 1,
                    **({"trace": "ucp306-vfa-meter-buffer-v1.json",
                        "stock_write": {"address": address, "length": 1, "handler": "0x1006c9df4"},
                        "semantics": "Single-byte masked write preserving other meter fields"}
                       if re.fullmatch(r"window-\d+-meter-(left|right)", name) else
                       {"semantics": "buffered text" if mask is None else "read-modify-write masked byte"})}
    return None


def offline_supported(prefix, name, detail, staged):
    if not name or not detail or staged or name == "auto-save" or detail.get("read_only") or detail.get("disabled"):
        return False
    if prefix in fleet.VFA and name in ("layout-mode", "layout-windows", "layout-slot"):
        return True
    if prefix in fleet.VFA and name in ("layout-column-left-x", "layout-column-right-x", "layout-column-bar-width"):
        return True  # Local catalog with an explicit frame mode is required at runtime.
    if name == "tally-target":
        return prefix in fleet.TALLY_FIELDS
    if name == "graticule-preset":
        return prefix in fleet.CONVERTER_GRATICULES
    if name.endswith("-graticule-preset"):
        return prefix in fleet.VFA
    return field_details(prefix, name) is not None


def meter_samples():
    """Admit only restored, isolated raw changes in the recorded CLD bench run."""
    source = json.loads(HX_METER_EVIDENCE.read_text())
    if not source["serial"].startswith("CLD") or not source["restored_to_baseline"]:
        return {}
    names = {"style": "meter-style", "combination": "meter-combination",
             "transparency": "meter-transparency", "scale": "meter-show-scale",
             "bar_scale": "meter-scale", "bar_ballistics": "meter-bar-ballistics",
             "float_ballistics": "meter-float-ballistics", "margin_percent": "meter-margin",
             "reference_level": "meter-reference-level", "bar_thickness": "meter-thickness",
             "yellow_start_dbfs": "meter-yellow-start", "green_start_dbfs": "meter-green-start",
             **{f"group_{i}": f"meter-group-{i}" for i in range(1, 5)}}
    baseline = bytes.fromhex(source["baseline_registers_0x60_0x66_hex"])
    if source["final_registers_0x60_0x66_hex"] != baseline.hex():
        return {}
    samples = {}
    for test in source["tests"]:
        name = names.get(test["field"])
        detail = field_details("CLD", name) if name else None
        if not detail or "address" not in detail:
            continue
        address, mask = int(test["offset"], 16), int(test["mask"], 16)
        before, after, restored = (bytes.fromhex(test[k]) for k in ("before", "after", "restored"))
        if (address != detail["address"] or mask != detail["mask"] or len(after) != len(baseline)
                or before != baseline or restored != baseline or not 0x60 <= address <= 0x66):
            continue
        delta = [a ^ b for a, b in zip(before, after)]
        if not any(delta) or any(v & ~(mask if i == address-0x60 else 0) for i, v in enumerate(delta)):
            continue
        encoded = after[address-0x60] & mask
        choices = [label for label, bits in detail["choices"].items() if bits == encoded]
        if not choices:
            continue
        shift = (mask & -mask).bit_length() - 1
        decoded = encoded >> shift
        if name == "meter-thickness":
            decoded = (decoded + 1) * 2
        elif name == "meter-margin":
            decoded /= 2
        elif name in ("meter-yellow-start", "meter-green-start"):
            decoded = -decoded / 2
        if decoded != test["readback"]:
            continue
        samples[name] = {"source": HX_METER_EVIDENCE.name, "prefix": "CLD",
                         "firmware": source["firmware"], "tested_candidate_value": choices[0],
                         "recorded_readback": test["readback"], "address": address, "mask": mask,
                         "before": before.hex(), "after": after.hex(), "restored": restored.hex(),
                         "scope": "one decimator-net register readback and restore"}
    return samples


def native_handler(address, site):
    pc = int(address, 16) - 2**32
    if pc in VFA_WINDOW_LAYOUT_SITES:
        return "0x1006c85a4"
    if pc in VFA_CALLBACKS:
        return hex(2**32 + VFA_CALLBACKS[pc])
    if pc in VFA_NATIVE_SITES:
        return hex(2**32 + VFA_NATIVE_SITES[pc])
    for table in (CONVERTER_GRATICULE_SITES, CONVERTER_PANEL_SITES):
        if pc in table:
            return hex(2**32 + table[pc][1])
    return site.get("handler")


VFA_COLOUR_FIELDS = frozenset(("background-colour", "border-colour", "umd-foreground",
    "umd-background", "format-foreground", "format-background", "outside-safe-action-colour",
    "safe-action-colour", "safe-title-colour", "centre-cross-colour"))
VFA_SETUP_FIELDS = VFA_COLOUR_FIELDS | frozenset((
    "meter-combination", "meter-transparency", "meter-show-scale", "meter-scale",
    "meter-bar-ballistics", "meter-float-ballistics", "meter-reference-level",
    "meter-yellow-start", "meter-green-start", "lcd-off-time", "return-to-status-time",
    "auto-save", "demo-cycle-type", "demo-cycle-time"))


def vfa_menu(prefix, name):
    """Stock menu labels and their CLI values where the native UI is traced."""
    if prefix not in fleet.VFA:
        return None
    if name == "layout":
        return {"routine": "0x1006b1e24", "items": [
            {"label": f"{i+1} - {label}", "value": str(i+1), "code": i}
            for i, label in enumerate(LAYOUT_SLOTS)]}
    bulk = re.fullmatch(r"meter-pairs-(left|right)-all", name or "")
    if bulk and prefix in fleet.VFA_AUDIO_METERS:
        maximum = fleet.meter_pair_field(prefix, 0, bulk[1])[2]
        return {"routine": "0x1006c9534", "items": [
            {"label": str(code), "value": str(code), "code": code} for code in range(maximum + 1)]}
    count = fleet.VFA[prefix][0]
    if name == "hdmi-type" or (prefix in fleet.VFA_HDMI_OUTPUTS and
                                re.fullmatch(r"hdmi-\d+-type", name or "")):
        choices = fleet.fields_for(prefix)[name][3]
        labels = ("DVI RGB 4:4:4, No audio passed", "HDMI RGB 4:4:4, 2 Audio channels passed",
                  "HDMI YCbCr 4:4:4, 2 Audio channels passed", "HDMI YCbCr 4:2:2, 2 Audio channels passed",
                  "HDMI RGB 4:4:4, 8 Audio channels passed", "HDMI YCbCr 4:4:4, 8 Audio channels passed",
                  "HDMI YCbCr 4:2:2, 8 Audio channels passed")
        return {"routine": "0x1006b29f8", "items": [
            {"label": label, "value": value, "code": code,
             "menu_index": code >> (3 if name != "hdmi-type" else 0)}
            for label, (value, code) in zip(labels, choices.items(), strict=True)]}
    if prefix in fleet.VFA_HDMI_OUTPUTS and re.fullmatch(r"hdmi-\d+-source", name or ""):
        return {"routine": "0x1006b2be4", "items": [
            {"label": f"Input {i+1}" if i < 4 else "MultiViewer", "value": value, "code": code}
            for i, (value, code) in enumerate(fleet.fields_for(prefix)[name][3].items())]}
    if name == "multiview-format":
        return {"routine": "0x1006b9dc0", "items": multiview_format_menu(prefix)}
    if name in ("output", "multiview-audio"):
        items = [{"label": f"Window {i+1}", "value": str(i+1),
                  "code": 2*i+1 if name == "output" else i} for i in range(count)]
        if name == "output":
            items.insert(0, {"label": "MultiViewer", "value": "multiview", "code": 0})
        return {"routine": "0x1006b9dc0", "items": items}
    if name == "window-count":
        return {"routine": "0x1006b9dc0", "items": [
            {"label": str(i+1), "value": str(i+1), "code": i} for i in range(count)]}
    if name == "multiview-reference":
        return {"routine": "0x1006b1e24", "items": [
            {"label": "Free-run", "value": "free-run", "code": 0},
            {"label": "Window 1", "value": "1", "code": 1}],
            "note": "Callback also encodes windows 2–4. Their menu visibility is unconfirmed."}
    if name in VFA_SETUP_FIELDS and name in fleet.fields_for(prefix):
        _, _, _, choices = fleet.fields_for(prefix)[name]
        labels = {
            "meter-combination": ["Bar and Float", "Bar only", "Float only"],
            "meter-transparency": ["0%", "25%", "50%"],
            "meter-scale": ["AES/EBU", "VU", "Extended VU", "BBC (IEC 2a)",
                            "EBU (IEC 2b)", "DIN (IEC 1a)", "NORDIC (IEC 1b)"],
            "meter-bar-ballistics": ["VU", "IEC1", "IEC2"],
            "meter-float-ballistics": ["VU", "IEC1", "IEC2"],
            "meter-reference-level": ["-20 dBFS", "-18 dBFS", "-15 dBFS"],
            "demo-cycle-type": ["None", "Output Select", "Multi-View Windows", "Multi-View Layouts"],
        }
        if name in ("meter-yellow-start", "meter-green-start", "demo-cycle-time", "meter-show-scale"):
            return None  # Numeric spin boxes, represented by their range in the field.
        if name in VFA_COLOUR_FIELDS:
            labels[name] = [("None" if value == "none" else
                            value.title() if "-" not in value else
                            f"{value.rsplit('-', 1)[0].title()} (Transparency {value.rsplit('-', 1)[1]}%)")
                           for value in choices]
        display = labels.get(name, list(choices))
        return {"routine": "0x1006b1e24", "items": [
            {"label": label, "value": value, "code": code}
            for label, (value, code) in zip(display, choices.items(), strict=True)]}
    return None


def generate(data, native=None):
    native = native if native is not None else json.loads(HANDLERS.read_text())["handlers"]
    samples = meter_samples()
    result = {"schema_version": 1, "executable_sha256": data["scope"].split()[-1],
              "denominators": {"prefixes": len(data["models"]), "unique_construction_sites": len(data["sites"])},
              "scope": "Static ARM evidence. Sites and inferred instances are not confirmed visible controls.",
              "hardware_writes_enabled": False, "models": {}}
    order = list(PRIORITY) + sorted(set(data["models"]) - set(PRIORITY))
    labels = {}
    label_sites = {}
    previous = {}
    for address, site in sorted(data["sites"].items(), key=lambda item: int(item[0], 16)):
        key = (site["family"], site["tab"])
        if site["kind"] == "Label":
            previous[key] = (site["text"], address)
        else:
            label, label_site = previous.get(key, (None, None))
            labels[address] = label
            label_sites[address] = label_site
    for prefix in order:
        model = data["models"][prefix]
        instances = {}
        for item in model_instances(data, prefix):
            instances.setdefault(item["site"], []).append(item)
        rows = []
        for address in model["sites"]:
            site = data["sites"][address]
            if site["kind"] == "Label":
                continue
            pc = int(address, 16) - 2**32
            if model["family"] == "VFA" and pc == 0x6b91e8 and not vfa_gpi_menu_size(prefix):
                continue
            hdmi_kind = VFA_HDMI_SITES.get(pc) if model["family"] == "VFA" else None
            layout_aspect = VFA_LAYOUT_ASPECT_SITES.get(pc) if model["family"] == "VFA" else None
            layout_unlabeled = VFA_UNLABELED_LAYOUT.get(int(address, 16)) if model["family"] == "VFA" else None
            if hdmi_kind == "source" and prefix not in fleet.VFA_HDMI_OUTPUTS:
                continue
            if hdmi_kind == "type" and prefix in ("OAA", "OBA"):
                continue
            loop = VFA_LOOP_SITES.get(pc) if model["family"] == "VFA" else None
            if loop and prefix not in fleet.VFA_HDMI_OUTPUTS:
                continue  # Stock hides both groups and labels when flag 0x53 is clear.
            if model["family"] == "VFA" and (
                pc == 0x6b6478 or (pc == 0x6b6418 and prefix not in fleet.VFA_UMD_JUSTIFY)
            ):
                continue  # The command is hidden, and justification follows flag 0x53/0x52.
            handler = site.get("handler")
            mapping = {"CPA": CPA_HANDLERS, "KPA": KPA_HANDLERS, "VFA": VFA_HANDLERS}[model["family"]]
            if model["family"] == "VFA" and pc in VFA_NATIVE_SITES:
                handler = hex(2**32 + VFA_NATIVE_SITES[pc])
            name = site.get("field") or mapping.get(handler[-6:] if handler else "")
            if hdmi_kind:
                name = (f"hdmi-1-{hdmi_kind}" if prefix in fleet.VFA_HDMI_OUTPUTS else "hdmi-type")
            if layout_aspect:
                name = "layout-window-" + layout_aspect[0]
            layout_size = ({"window-24": ("umd-size", "UMDs"),
                            "window-30": ("status-size", "Status")}.get(layout_unlabeled[0])
                           if layout_unlabeled else None)
            layout_position = ({"window-1c": ("umd-x", "UMDs X"), "window-20": ("umd-y", "UMDs Y"),
                                "window-28": ("status-x", "Status X"), "window-2c": ("status-y", "Status Y")}
                               .get(layout_unlabeled[0]) if layout_unlabeled else None)
            layout_meter = ({"window-54": ("meter-y", "Meters Y"),
                             "window-59": ("meter-span", "Meters vertical span")}
                            .get(layout_unlabeled[0]) if layout_unlabeled else None)
            if layout_unlabeled:
                name = "layout-" + (layout_size[0] if layout_size else
                                    layout_position[0] if layout_position else
                                    layout_meter[0] if layout_meter else layout_unlabeled[0])
            if model["family"] == "VFA" and name in VFA_SETUP_FIELDS:
                if prefix not in fleet.fields_for(prefix)[name][0]:
                    continue
            layout_panel = VFA_LAYOUT_PANEL_SITES.get(pc) if model["family"] == "VFA" else None
            layout_column = LABELS.get(pc) if model["family"] == "VFA" else None
            if layout_column:
                name = "layout-column-" + layout_column[0].lower().replace(" ", "-")
            if layout_panel:
                name = layout_panel[0]
            if model["family"] == "VFA" and pc == 0x6b6418:
                name = "umd-justify"
            if loop:
                name = loop[0]
            preview = KPA_PREVIEW_SITES.get(pc) if model["family"] == "KPA" else None
            if preview:
                name = preview[0]
            custom_name = {
                0x6966ec: ("0x10069f27c", "0x10069f294"),
                0x6cf2b8: ("0x1006e0bd8", "0x1006e0bf0"),
                0x6b2640: ("0x1006c1484", "0x1006c149c"),
            }.get(pc)
            if custom_name:
                name = "custom-name"
            if pc == 0x6cf500 and model["family"] == "KPA":
                name = "hdmi-input-type"
            if pc == 0x6cf580 and prefix in ("KPA", "KPB"):
                name = "genlock-input-status"
            if prefix in ("KPA", "KPB") and pc in (0x6cf400, 0x6cf480):
                name = "sdi-input-status" if pc == 0x6cf400 else "hdmi-input-status"
            resolved = instances.get(address, [])
            if resolved and not name:
                name = resolved[0]["name"]
            graticule_selector = VFA_ALL_GRATICULE_SELECTORS.get(pc) if model["family"] == "VFA" else None
            layout_control = VFA_LAYOUT_CONTROLS.get(pc) if model["family"] == "VFA" else None
            if graticule_selector:
                name = graticule_selector[0]
            if layout_control:
                name = layout_control[0]
            if model["family"] == "VFA" and pc in (0x6b659c, 0x6b6650):
                if prefix not in fleet.VFA_AUDIO_METERS:
                    continue
                name = "meter-pairs-" + ("left" if pc == 0x6b659c else "right") + "-all"
            detail = field_details(prefix, name) if name else None
            if model["family"] == "VFA" and name == "layout":
                detail = {"address": 0x36, "mask": 31, "length": 1,
                          "handler": "0x1006c240c", "write_call": "0x1006c24d8",
                          "trace": "ucp306-vfa-layout-menu-v1.json",
                          "semantics": "Stock writes a full byte containing the low five selector bits. "
                                       "The fixture preserves upper bits. Layout payloads remain separate."}
            converter_preset = name == "graticule-preset" and prefix in fleet.CONVERTER_GRATICULES
            if converter_preset:
                trace = CONVERTER_GRATICULE_TRACE["families"]["KPA" if model["family"] == "KPA" else "CPA"]
                preset_name = resolved[0]["value"]
                detail = {"trace": "ucp306-converter-graticule-v1.json",
                          "handler": trace["presets"][preset_name]["wrapper"],
                          "blocks": CONVERTER_GRATICULE_TRACE["blocks"],
                          "semantics": "Stock writes two four-byte geometry buffers. "
                                       "Fixture permits exact preset restoration from known presets."}
            if layout_aspect:
                detail = {"scope": "local staged layout", "stored_field": layout_aspect[2],
                          "record_bits": "0x2c..0x2d" if layout_aspect[2] == "window-10" else "0x2e..0x2f",
                          "handler": "0x1006c8428", "writer": "0x1006bf7e0",
                          "refresh": "0x1006bfc38", "refresh_site": "0x1006c0440" if
                          layout_aspect[2] == "window-10" else "0x1006c0464",
                          "validation": "0x1006b0a0c",
                          "semantics": "Stock validates and copies staged window records. The offline fixture "
                                       "changes only the selected serialized field.",
                          "instances": [{"name": f"layout-window-{i+1}-{layout_aspect[0]}",
                                         "stored_field": layout_aspect[2]}
                                        for i in range(fleet.VFA[prefix][0])],
                          "offline_fixture": "local layout selector; persistence disabled"}
            if layout_unlabeled:
                stored, callback = layout_unlabeled
                bit, width = layout_fields(fleet.VFA[prefix][0])[stored]
                detail = {"disabled": True, "scope": "unlabeled staged layout field",
                          "stored_field": stored, "record_bit": hex(bit), "width": width,
                          "handler": hex(callback), "writer": "0x1006bf7e0",
                          "trace": "ucp306-vfa-layout-aspects-v1.json",
                          "semantics": "Runtime field identified. Visible label and full semantics remain unverified."}
            if layout_size:
                detail.pop("disabled")
                detail.update(scope="local staged layout", read_only_fixture=False,
                              trace="ucp306-layout-size-headers-v1.json",
                              semantics="Size column aligned with native combo. Local fixture edits only the stored index. Physical behavior unverified.")
            if layout_position:
                detail.pop("disabled")
                detail.update(scope="local staged layout", trace="ucp306-overlay-position-check-v1.json",
                              read_only_fixture=False,
                              semantics="Native helper clamps overlay positions to frame bounds. "
                                        "Local edits require an explicit frame mode and reject clamping.")
            if layout_meter:
                detail.pop("disabled")
                detail.update(scope="local staged layout", trace="ucp306-meter-span-v1.json",
                              read_only_fixture=False,
                              semantics="Native validation uses the vertical span (index + 1) * 50. "
                                        "Local edits require a frame mode and reject clamping.")
            if layout_position or layout_size or layout_meter:
                key = (layout_position or layout_size or layout_meter)[0]
                detail["instances"] = [{"name": f"layout-window-{i+1}-{key}",
                                        "stored_field": detail["stored_field"]}
                                       for i in range(fleet.VFA[prefix][0])]
                detail["fixture_gate"] = ("explicit frame mode and unclamped overlay bounds"
                                          if layout_position or layout_meter else "known size index and unclamped bounds when mode is supplied")
            if hdmi_kind and detail:
                detail.update(
                    handler="0x1006c16a4" if hdmi_kind == "type" else "0x1006c1820",
                    trace="ucp306-vfa-hdmi-output-trace-v1.json",
                    semantics="Stock writes one byte. Per-output type retains source bits 0–2; "
                              "source retains type bits 3–5. Fixture preserves all adjacent bits."
                              if prefix in fleet.VFA_HDMI_OUTPUTS else
                              "Stock writes the selected low three bits as a full byte at 0x30.",
                )
                if prefix in fleet.VFA_HDMI_OUTPUTS:
                    detail["instances"] = [
                        {"name": f"hdmi-{i+1}-{hdmi_kind}", "address": 0x20+i,
                         "mask": 0x38 if hdmi_kind == "type" else 7}
                        for i in range(4)]
            if layout_column:
                _, offset, width = next(widget for widget in WIDGETS if widget[0] == pc)
                bit = {0x4c: 0x227, 0x50: 0x232, 0x58: 0x248}[offset]
                detail = {"scope": "offline layout catalog", "trace": "ucp306-layout-unlabeled-trace.json",
                          "record_bit": hex(bit if fleet.VFA[prefix][0] == 4 else bit + 0x2d),
                          "width": width, "display_add": int(offset == 0x58),
                          "writer": "0x1006a6d10", "commit": "0x1006bf7e0",
                          "semantics": "Preserve adjacent bits. Require frame mode and reject values needing native clamping."}
            if layout_control:
                if name in ("layout-mode", "layout-windows", "layout-slot"):
                    detail = {"scope": "offline catalog selection", "handler": layout_control[2],
                              "read": "0x1006a951c", "address_formula": "layout_offset(mode, windows, slot)",
                              "semantics": "Stock selection reads the selected SPI layout. The fixture selects only supplied local records."}
                else:
                    detail = {"disabled": True, "handler": layout_control[2],
                              "scope": {"layout-read": "SPI read", "layout-write": "persistent SPI programming",
                                        "layout-default": "replaces staged layout"}[name],
                              "semantics": "Device and bulk layout commands are disabled."}
            if graticule_selector:
                detail = {"disabled": True, "address": 0x80, "length": "8 * window_count",
                          "handler": "0x1006cade8", "write_call": "0x1006cb5ec",
                          "trace": "ucp306-vfa-graticule-all-selectors.json",
                          "offline_fixture": "graticule-all-preset for uniform known preset baselines",
                          "preset_check": "ucp306-vfa-graticule-bulk-check-v1.json",
                          "semantics": "Shared callback writes a buffered graticule range. "
                                       "Physical bulk effects and restoration remain unverified."}
            if custom_name:
                detail = {"disabled": True, "scope": "device identity",
                          "change_handler": custom_name[0], "commit_handler": custom_name[1],
                          "write_helper": "0x10068e3b8", "record_offset": 0x1e,
                          "length": 16, "trace": "ucp306-custom-name-trace.json",
                          "reader_trace": "ucp306-identity-reader-v1.json",
                          "reader": {"source": "decimctl EEPROM snapshot", "offset": 92, "length": 16},
                          "semantics": "Staged text commits through the shared writer. Wire address and persistence remain unverified."}
            if name == "hdmi-input-type" and model["family"] == "KPA":
                detail = {"read_only": True, "address": 0x14, "mask": 0x0f,
                          "trace": "ucp306-kpa-hdmi-input-type-trace.json",
                          "semantics": "Decode packing and colourimetry when input format is available."}
            if name in ("sdi-input-status", "hdmi-input-status", "genlock-input-status") and prefix in ("KPA", "KPB"):
                offset = {"sdi-input-status": 0x10, "hdmi-input-status": 0x12,
                          "genlock-input-status": 0x15}[name]
                detail = {"read_only": True, "address": offset, "length": 2,
                          "trace": "ucp306-kpa-genlock-status-trace.json",
                          "semantics": "Native format helper reads low byte and status. Unrecognized locked formats remain unknown."}
            if layout_panel:
                kind = layout_panel[3]
                detail = {"disabled": True, "scope": kind, "semantics": {
                    "preview": "local preview and overlap display; no direct device write",
                    "preset parameter": "local layout generation parameter; no direct device write",
                    "destructive command": "confirmed reset invokes layout-bank writes; prohibited",
                }[kind]}
                if pc == 0x6b5d58:
                    detail["range"] = [0, 32]
                if pc in (0x6b5a88, 0x6b5ae4, 0x6b5bbc):
                    detail["offline_fixture"] = ("local HD/SD input aspect selection and decoded values; no device write"
                                                 if pc == 0x6b5bbc else
                                                 "local preview preference with illustrative SVG; no device write")
            if preview:
                detail = {"disabled": True, "ui_only": True,
                          "semantics": "local aspect preview; no FPGA write in the callback"}
                detail["offline_fixture"] = ("local preview selector; no register write" if preview[2]
                                             else "local automatic mode preview; no register write")
                detail["trace"] = ("ucp306-kpa-preview-v1.json" if preview[2]
                                   else "ucp306-kpa-preview-sync-check-v1.json")
            if name == "lx-output-mode" and not prefix.startswith("LX"):
                detail = None
            if name == "output-3g-b" and prefix.startswith("LX"):
                detail = {"address": 0x2c, "mask": 1, "choices": {"A": 0, "B": 1},
                          "semantics": "UCP writes one byte; fixture preserves adjacent bits"}
            if site["tab"] == "Status" and site["kind"] == "Edit":
                label = labels.get(address)
                status_fields = {"Firmware Version": {"bytes": [3, 5],
                                                     "trace": "ucp306-firmware-display-trace.json"},
                                 "SDI Input Status": {"address": 0x10, "length": 2},
                                 "HDMI Input Status": {"address": 0x12, "length": 2}}
                if label in status_fields:
                    detail = {"read_only": True, "driver_candidate": status_fields[label],
                              "semantics": "decoded status snapshot"}
                    if label in ("SDI Input Status", "HDMI Input Status") and prefix in fleet.CPA_STATUS | fleet.KPA_LEGACY:
                        legacy = prefix in fleet.KPA_LEGACY
                        detail.update(trace="ucp306-converter-status-v1.json",
                                      formatter="0x1006dc250" if legacy else "0x10069ed80",
                                      refresh=("0x1006d92f8" if legacy else "0x10069c8bc")
                                      if label == "SDI Input Status" else
                                      ("0x1006d9330" if legacy else "0x10069c8ec"),
                                      semantics="Native status formatter with model-specific panel dispatch.")
            staged = bool(site.get("layout_field"))
            if layout_aspect or layout_unlabeled:
                staged = True
            if pc in VFA_WINDOW_LAYOUT_SITES:
                staged = True
                detail = {"instances": resolved, "writer": "0x1006a6d10",
                          "refresh": "0x1006bfc38", "handler": "0x1006c85a4",
                          "semantics": "Enter updates the layout buffer; persistence disabled"}
            if site.get("layout_field"):
                detail = {"layout_field": site["layout_field"], "writer": site["layout_writer"],
                          "semantics": "layout buffer only; persistent write disabled"}
                if pc in (0x6b5344, 0x6b53b8):
                    detail.update(trace="ucp306-tally-coordinates-v1.json", stored_range=[0, 2047],
                                  refresh="0x1006c06c4" if pc == 0x6b5344 else "0x1006c0734",
                                  commit="0x1006bfa40" if pc == 0x6b5344 else "0x1006bfac0")
            if resolved and detail is None:
                detail = {"instances": resolved, "semantics": "static field candidates"}
            if detail and resolved:
                detail["instances"] = resolved
            if name == "tally-target" and prefix in fleet.VFA and detail:
                _, mask = fleet.tally_targets(prefix)
                detail["stock_write"] = {"handler": "0x1006c2aa4", "address": 0x57,
                                         "length": 1, "mask": mask,
                                         "semantics": "masked menu index written as a full byte"}
                detail["trace"] = "ucp306-tally-write-trace.json"
                detail["stock_refresh"] = {"mask": 1, "trace": "ucp306-tally-refresh-v1.json",
                                           "scope": "Visible idle control projects bit 0. Index 2 can display Border after refresh."}
            transmit_site = model["family"] == "VFA" and pc == 0x6b62fc
            pair_site = model["family"] == "VFA" and pc in (0x6b659c, 0x6b6650)
            status_site = model["family"] == "VFA" and pc == 0x6b27ec
            if status_site:
                name = "status-format-1"
                detail = {"read_only": True, "address": 0x10, "stride": 2, "length": 2,
                          "count": fleet.VFA[prefix][0], "refresh": "0x1006bc598",
                          "formatter": "0x1006bf2e4", "trace": "ucp306-vfa-status-v1.json",
                          "format_table": "vfa_formats.json",
                          "semantics": "Native formatter text decoded from consecutive byte pairs. Physical display remains unverified."}
            if transmit_site:
                name = "test-transmit"
                detail = {"disabled": True, "scope": "command",
                          "handler": "0x1006c925c", "write_call": "0x1006c9324",
                          "trace": "ucp306-vfa-transmit-v1.json",
                          "semantics": "One-hot command at 0x300 or 0x301. No persistent readback established."}
            if detail and "masked byte" in detail.get("semantics", ""):
                detail["semantics_scope"] = "offline fixture; stock preservation requires separate trace"
            confidence = "static-only" if detail else "unknown"
            unlabeled = None
            if model["family"] == "VFA":
                for index, (widget_pc, offset, width) in enumerate(WIDGETS):
                    if pc == widget_pc:
                        bit = (0x227, 0x232, 0x23d, 0x248)[index]
                        unlabeled = {"trace": "ucp306-layout-unlabeled-trace.json",
                                     "runtime_offset": hex(offset), "width": width,
                                     "record_bit": hex(bit if fleet.VFA[prefix][0] == 4 else bit + 0x2d),
                                     "display_add": int(width == 5), "commit": "0x1006bf7e0",
                                     "refresh": "0x1006bfc38", "writer": "0x1006a6d10",
                                     "meaning": "meter span inferred from native geometry" if layout_meter else "overlay position inferred from native geometry" if layout_position else "Size column heading" if layout_size else "column heading" if layout_column else "unresolved; editing disabled"}
                        break
            sample = samples.get(name) if prefix == "CLD" else None
            if sample:
                confidence = "hardware-sample"
            label = labels.get(address)
            label_evidence = "preceding label in tab" if label else "unresolved"
            if model["family"] == "VFA" and pc in (0x6b5344, 0x6b53b8, 0x6b542c):
                label = {0x6b5344: "X", 0x6b53b8: "Y", 0x6b542c: "Size"}[pc]
                label_evidence = "native Tallies column heading and numeric control"
            if transmit_site:
                label = "Test Transmit"
                label_evidence = "native heading and numbered button constructor"
            if pair_site:
                label = "Pairs on Left" if pc == 0x6b659c else "Pairs on Right"
                label_evidence = "native group heading and bulk callback; numeric codes only"
            if custom_name:
                label = "Custom Name"
                label_evidence = "constructor and staged text callback"
            if pc == 0x6cf500 and model["family"] == "KPA":
                label = "HDMI Input Type"
                label_evidence = "native constructor and read-only refresh"
            if prefix in ("KPA", "KPB") and pc in (0x6cf400, 0x6cf480, 0x6cf580):
                label = {0x6cf400: "SDI Input Status", 0x6cf480: "HDMI Input Status",
                         0x6cf580: "Genlock Input Status"}[pc]
                label_evidence = "native constructor and read-only refresh"
            if layout_panel:
                label = layout_panel[1]
                label_evidence = "constructor label and callback"
            if layout_column:
                label = layout_column[0]
                label_evidence = "native column heading and widget position"
            if graticule_selector:
                label = graticule_selector[1]
                label_evidence = "native constructor string and shared callback"
            if layout_control:
                label = layout_control[1]
                label_evidence = "native constructor string and callback"
            if preview:
                label = preview[1]
                label_evidence = "constructor widget position and preview callback"
            if loop:
                label = loop[1]
                label_evidence = "constructor label and radio group callback"
            if hdmi_kind:
                label = ("HDMI Output 1 Type" if hdmi_kind == "type" else "1 Source")
                label_evidence = "numbered constructor label and native callback"
            if layout_meter:
                label = layout_meter[1]
                label_evidence = "native column validation geometry and widget placement; inferred label"
            if layout_position:
                label = layout_position[1]
                label_evidence = "native overlay geometry and section placement; inferred label"
            if layout_size:
                label = "Size"
                label_evidence = "native Size column header and selector placement in " + layout_size[1]
            if layout_aspect:
                label = layout_aspect[1]
                label_evidence = "native layout column header and selector refresh"
            if model["family"] == "VFA" and pc == 0x6b91e8:
                label = "GPI Configuration"
                label_evidence = "constructor label and native callback"
            if model["family"] == "VFA" and pc == 0x6b6418:
                label = "UMD Justify"
                label_evidence = "constructor label and callback"
            if model["family"] == "KPA" and pc in KPA_CONTROL_LABELS:
                label = KPA_CONTROL_LABELS[pc]
                label_evidence = "constructor widget position and callback"
            if pc in VFA_WINDOW_LAYOUT_SITES:
                label = VFA_WINDOW_LAYOUT_SITES[pc][0]
                label_evidence = "derived from constructor, refresh and serializer"
            if pc in VFA_ACTION_SITES:
                action, value, _ = VFA_ACTION_SITES[pc]
                label = f"{action} {value}"
                label_evidence = "constructor tag and shared callback"
            routine = (detail["handler"] if converter_preset else "0x1006bf2e4" if status_site else "0x1006c925c" if transmit_site else "0x1006c9534" if pair_site else
                       "0x1006bf7e0" if layout_column else layout_control[2] if layout_control else "0x1006cade8" if graticule_selector else
                       custom_name[0] if custom_name else native_handler(address, site))
            colour_trace = KPA_COLOUR_TRACE.get(name) if model["family"] == "KPA" else None
            if colour_trace and colour_trace["handler"] != routine:
                raise ValueError(f"Colour handler mismatch at {address}")
            evidence = native.get(routine, {})
            writes = evidence.get("writes", [])
            preservation = []
            for write in writes:
                matches = [re.search(r"& (0x[0-9a-f]+) \|", line)
                           for line in write["preceding_assignments"]]
                preservation.extend(int(m[1], 16) for m in matches if m and int(m[1], 16) <= 255)
            if not name and site.get("action"):
                name = site["action"]["name"]
            menu = vfa_menu(prefix, name) if model["family"] == "VFA" else None
            if (model["family"] in ("CPA", "KPA") and name
                    and (re.fullmatch(r"(sdi|hdmi)-audio-pair-\d+", name)
                         or name in ("lcd-off-time", "return-to-status-time"))
                    and detail and "choices" in detail and site["options"]):
                choices = detail["choices"]
                if len(choices) == len(site["options"]):
                    menu = {"routine": "0x100696204" if model["family"] == "CPA" else "0x1006d6738",
                            "items": [{"label": label, "value": value, "code": code}
                                      for label, (value, code) in zip(site["options"], choices.items(), strict=True)]}
            menu_key = ("cpa-" + name if model["family"] == "CPA" and name and "cpa-" + name in CONVERTER_MENUS
                        else name if model["family"] == "KPA" else None)
            if menu_key in CONVERTER_MENUS and detail and "choices" in detail:
                traced = CONVERTER_MENUS[menu_key]
                choices = detail["choices"]
                if [item["value"] for item in traced["items"]] != list(choices):
                    raise ValueError(f"KPA aspect menu mismatch at {address}")
                menu = {"routine": traced["handler"], "items": [
                    {"label": item["label"], "value": item["value"], "code": choices[item["value"]]}
                    for item in traced["items"]]}
            if name in VFA_SETUP_FIELDS and menu and site["options"]:
                if len(menu["items"]) != len(site["options"]):
                    raise ValueError(f"menu length mismatch at {address}")
                for item, stock_label in zip(menu["items"], site["options"], strict=True):
                    item["label"] = stock_label
            pattern_trace = None
            if name in ("test-pattern", "converter-test-pattern") and detail and "choices" in detail:
                pattern_trace = TEST_PATTERNS[model["family"]]
                choices = detail["choices"]
                if len(choices) != len(pattern_trace["items"]):
                    raise ValueError(f"Native test pattern count differs at {address}")
                menu = {"routine": pattern_trace["handler"], "items": [
                    {"label": item["label"], "value": value, "code": code}
                    for item, (value, code) in zip(pattern_trace["items"], choices.items(), strict=True)]}
            audio_trace = TEST_AUDIO.get(model["family"], {}).get(name)
            if audio_trace and detail and "choices" in detail:
                choices = detail["choices"]
                menu = {"routine": audio_trace["handler"], "items": [
                    {"label": item["label"], "value": value, "code": code}
                    for item, (value, code) in zip(audio_trace["items"], choices.items(), strict=True)]}
            selector_trace = LAYOUT_UNLABELED_MENUS.get(layout_unlabeled[0]) if layout_unlabeled else None
            if selector_trace:
                menu = {"routine": selector_trace["handler"], "items": [
                    {"label": label, "value": str(code), "code": code}
                    for code, label in enumerate(selector_trace["labels"])]}
                detail.update(refresh_load=selector_trace["refresh_load"],
                              read_only_fixture=not bool(layout_size or layout_meter), menu_trace="ucp306-layout-selectors-unlabeled-v1.json")
            rows.append({"site": address, "tab": site["tab"], "kind": site["kind"],
                         "label": label, "label_evidence": label_evidence,
                         "constructor_text": site["text"],
                         "menu_options": ([item["label"] for item in pattern_trace["items"]]
                                          if pattern_trace else
                                          [item["label"] for item in audio_trace["items"]]
                                          if audio_trace else selector_trace["labels"]
                                          if selector_trace else site["options"]),
                         "traced_menu": (
                             layout_aspect_menu(layout_aspect) if layout_aspect else
                             {"routine": "0x1006bbe84", "items": [
                                 {"label": str(code), "value": str(code), "code": code}
                                 for code in range(vfa_gpi_menu_size(prefix))],
                              "note": "Numeric entries; electrical functions unverified."}
                             if model["family"] == "VFA" and pc == 0x6b91e8 else
                             layout_selector_menu(prefix, name) if layout_control else
                             layout_panel_menu(pc) if layout_panel else
                             {"routine": "0x1006b1e24", "items": [
                                 {"label": label, "value": value, "code": code}
                                 for code, (label, value) in enumerate((("Centre", "centre"), ("Left", "left"), ("Right", "right")))]}
                             if model["family"] == "VFA" and pc == 0x6b6418 else
                             {"routine": "0x1006b1e24", "items": [
                                 {"label": label, "value": value, "code": code}
                                 for label, value, code in (("No", "off", 0), ("Yes", "on", loop[2]))]}
                             if loop and prefix in fleet.VFA_HDMI_OUTPUTS else
                             {"routine": "0x1006ced08", "items": [
                                 {"label": label, "value": value, "code": code}
                                 for label, value, code in (("Limited", "limited", 0), ("Full", "full", KPA_READ_MASKS[name][1]))]}
                             if prefix in fleet.KPA_FAMILY and name in ("hdmi-rgb-range", "hdmi-ycbcr-range") else
                             {"routine": "0x1006ced08", "items": [
                                 {"label": label, "value": str(code), "code": code}
                                 for code, label in enumerate(("4:3", "14:9", "16:9"))]}
                             if model["family"] == "KPA" and name in ("sd-input-aspect", "sd-output-aspect")
                             else menu),
                         "action_value": resolved[0].get("value") if pc in VFA_ACTION_SITES or converter_preset else None,
                         "handler": detail["handler"] if (hdmi_kind or layout_aspect or layout_unlabeled or transmit_site or pair_site or converter_preset) and detail else
                                    routine if graticule_selector or layout_control or layout_column else custom_name[0] if custom_name else
                                    routine if loop or layout_panel or pc == 0x6b6418 else handler,
                         "write_calls": ([{"address": "0x1006c98f0" if fleet.VFA[prefix][0] in (4, 16)
                                                           else "0x1006c9cdc", "register": "0x70",
                                           "length": fleet.meter_buffer_span(prefix)[1],
                                           "link": "bulk-meter"}] if pair_site else
                                         [{"address": "0x1006cb5ec", "register": "0x80",
                                           "length": "8 * window_count", "link": "shared-callback"}]
                                         if graticule_selector else site["writes"]), "control": name,
                         "native_evidence": {"routine": routine, "decompilation_available": evidence.get("available", False),
                                             **({"colour_trace": "ucp306-kpa-colour-handlers-v1.json",
                                                 "clear_instruction": colour_trace["clear_instruction"],
                                                 "write_call": colour_trace["write_call"],
                                                 "address": colour_trace["address"],
                                                 "mask": colour_trace["mask"]} if colour_trace else {}),
                                             **({"audio_routing_trace": "ucp306-audio-routing-v1.json",
                                                 "preceding_label_site": label_sites.get(address),
                                                 "scope": "Native label literal. Widget association inferred from construction order."}
                                                if prefix in fleet.AUDIO_ROUTING and name and
                                                re.fullmatch(r"(sdi|hdmi)-audio-pair-\d+", name) else {}),
                                             **({"test_pattern_trace": "ucp306-test-patterns-v1.json"}
                                                if pattern_trace else {}),
                                             **({"test_audio_trace": "ucp306-test-audio-v1.json",
                                                 "stock_write": audio_trace["write"]}
                                                if audio_trace else {}),
                                             **({"meter_trace": "ucp306-vfa-meter-buffer-v1.json",
                                                 "callback": "0x1006c9534",
                                                 "buffer_trace": "ucp306-vfa-meter-buffer-v1.json"} if pair_site else {}),
                                             **({"unlabeled_layout_widget": unlabeled} if unlabeled else {}),
                                             "preserve_mask_candidates": sorted(set(preservation)),
                                             "index": "ucp306-handler-semantics.json" if evidence else None},
                         "hardware_sample": sample,
                         "field": detail, "refresh": {
                             **read_evidence(pc, prefix, name),
                             **({"routine_candidate": "0x1006bbe84",
                                 "trace": "ucp306-vfa-meter-refresh-v1.json",
                                 "address": 0x70, "length": fleet.meter_buffer_span(prefix)[1],
                                 "field_verified": False,
                                 "scope": "Native meter bit extraction; radio labels unverified"}
                                if pair_site else {}),
                             **({"routine": "0x1006bfc38", "stored_field": layout_aspect[2]}
                                if layout_aspect else {}),
                             **({"routine": "0x1006bc5cc", "scope": "per-output type and source"
                                 if prefix in fleet.VFA_HDMI_OUTPUTS else "global type at 0x30"}
                                if hdmi_kind else {}),
                             **({"layout_refresh": "0x1006bfc38"} if layout_column else {}),
                             **({"routine": "0x1006bc598", "first_offset": 16, "stride": 2}
                                if status_site else {}),
                             "menu_routine": (vfa_menu(prefix, name) or {}).get("routine")
                             if model["family"] == "VFA" else None},
                         "gate": {"prefix": prefix, "dispatch_args": model["args"], "firmware": "unverified",
                                  **({"visible": True, "native_flags": ["0x54", "0x55", "0x50", "0x51"]}
                                     if model["family"] == "VFA" and pc == 0x6b91e8 else {}),
                                  **({"visible": prefix in fleet.VFA_HDMI_OUTPUTS,
                                      "native_flag": "0x53"} if loop else {}),
                                  **({"native_flag": "0x53", "per_output": prefix in fleet.VFA_HDMI_OUTPUTS}
                                     if hdmi_kind else {})},
                         "confidence": {"mapping": confidence, "label": "inferred" if label else "unknown",
                                        "hardware": "sample readback and restore" if sample else "unverified"},
                         "offline_edit_disabled": not offline_supported(prefix, name, detail, staged),
                         "hardware_write_enabled": False})
        for row in rows:
            field = row.get("field") or {}
            gaps = []
            if not row.get("label"):
                gaps.append("label-unresolved")
            elif row["label_evidence"] == "preceding label in tab":
                gaps.append("label-association-inferred")
            if not field or (field.get("disabled") and not field.get("ui_only")
                             and not field.get("scope") and not any(
                                 key in field for key in ("address", "stored_field", "handler",
                                                          "change_handler", "commit_handler"))):
                gaps.append("field-mapping-unresolved")
            elif field.get("scope") == "unlabeled staged layout field":
                gaps.append("field-meaning-unresolved")
            elif field.get("scope") == "device identity":
                gaps.append("wire-address-and-persistence-unverified")
            if row["gate"]["firmware"] == "unverified":
                gaps.append("firmware-gate-unverified")
            if row["confidence"]["hardware"] == "unverified":
                gaps.append("hardware-unverified")
            row["evidence_gaps"] = gaps
        counts = {"construction_sites": len(model["sites"]), "interactive_sites": len(rows),
                  "static_only_sites": sum(r["confidence"]["mapping"] == "static-only" for r in rows),
                  "unknown_sites": sum(r["confidence"]["mapping"] == "unknown" for r in rows),
                  "hardware_verified_sites": sum(r["confidence"]["mapping"] == "hardware-sample" for r in rows),
                  "evidence_gaps": {gap: sum(gap in r["evidence_gaps"] for r in rows)
                                    for gap in sorted({g for r in rows for g in r["evidence_gaps"]})}}
        result["models"][prefix] = {"model": model["model"], "family": model["family"],
                                    "dispatch": model["dispatch"], "counts": counts, "sites": rows}
    return result


def summary(data):
    lines = [
        "# UCP offline parity checkpoint", "",
        "The [version 1 ledger](evidence/ucp306-parity-v1.json) records candidate controls by prefix.",
        "The source has 30 prefixes and 616 unique construction sites. Counts below are",
        "per-prefix interactive sites after inferred visibility filtering, including shared",
        "callbacks and excluding labels. They are not counts of confirmed visible controls.",
        "Static-only means a candidate mapping exists. Hardware-verified counts a recorded",
        "readback and restore sample on the specified device and firmware only. It does not",
        "establish all values or stock UCP behavior. Unknown includes unresolved actions and",
        "read-only fields without a confirmed mapping. No hardware writes are enabled by the fleet CLI.",
        "", "| Prefix | Model | Sites | Interactive | Static-only | Unknown | Hardware-verified |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for prefix, model in data["models"].items():
        c = model["counts"]
        lines.append(f"| {prefix} | {model['model']} | {c['construction_sites']} | "
                     f"{c['interactive_sites']} | {c['static_only_sites']} | {c['unknown_sites']} | "
                     f"{c['hardware_verified_sites']} |")
    lines += ["", "## Evidence gaps by prefix", "",
              "Counts overlap. An inferred label association and an unknown label are tracked separately.",
              "Firmware and hardware evidence apply only to the recorded sample.", "",
              "| Prefix | Unknown label | Inferred label association | Missing field mapping | Unresolved field meaning | Firmware unverified | Hardware unverified |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for prefix, model in data["models"].items():
        gaps = model["counts"]["evidence_gaps"]
        counts = [gaps.get(key, 0) for key in ("label-unresolved", "label-association-inferred",
                  "field-mapping-unresolved", "field-meaning-unresolved",
                  "firmware-gate-unverified", "hardware-unverified")]
        lines.append(f"| {prefix} | " + " | ".join(map(str, counts)) + " |")
    lines += [
        "", "## Remaining gaps", "",
        "- 12G-CROSS and MD-HX include unresolved audio, color-space and setup callbacks. "
        "Firmware gates and physical routing remain unverified.",
        "- CLD meter samples come from the [recorded bench audit]"
        "(evidence/hx-audio-meter-register-mapping-2026-11-17.json) on firmware 2.0. "
        "The raw combination code 0 has no matching stock UCP menu option in the recovered "
        "mapping, so that sample is excluded. Unknown baseline values cannot be edited through "
        "the strict fixture workflow.",
        "- DMON-QUAD and MD-QUAD 3 need independent validation of window, tally, meter and "
        "graticule controls. Layout edits remain offline. Public geometry tests are synthetic "
        "and do not establish a physical read or identify a connected unit.",
        "- MD-LX output mode, HDMI type and 3G selection have static candidates. Custom name, "
        "persistent settings and physical output behavior remain unverified.",
        "- MC-DMON-QUAD has a tally menu alias under its one-bit mask. The CLI leaves that "
        "selector disabled. Remaining families retain unresolved callbacks, labels, dynamic menus "
        "and firmware gates in the ledger.",
        "- The layout serializer has additional unnamed fields. Their bit positions are recorded "
        "in the schema, with semantic names and device effects still unresolved.",
        "- The [layout column trace](evidence/ucp306-layout-unlabeled-trace.json) "
        "links Left X, Right X and Bar Width to buffered fields. Offline catalog edits "
        "require a frame mode and a baseline that survives native normalization. "
        "The [native column check](evidence/ucp306-layout-columns-check-v1.json) compares "
        "3,350 window records across four modes. The third widget remains unidentified and is exposed as read-only feedback.",
        "- The [unlabeled selector trace](evidence/ucp306-layout-selectors-unlabeled-v1.json) "
        "recovers the 8/16/32 menus and the 50–800 menu without assigning unconfirmed headings. "
        "All eight unlabeled layout fields are available as read-only fixture feedback.",
        "- The [VFA menu trace](evidence/ucp306-vfa-menu-trace.json) records dynamic format "
        "labels and codes. Reference choices beyond Window 1 have unconfirmed menu visibility.",
        "- The [All graticule selector trace](evidence/ucp306-vfa-graticule-all-selectors.json) "
        "identifies three selectors sharing a buffered callback. The offline fixture permits uniform "
        "known preset baselines only. The [native byte check](evidence/ucp306-vfa-graticule-bulk-check-v1.json) "
        "compares all three presets. Mixed and custom baselines stay disabled. Physical effects remain unverified.",
        "- The [layout selector trace](evidence/ucp306-layout-selectors.json) maps Mode, "
        "Windows and Layout to the stock read callback. The offline catalog selects supplied "
        "records only. Read, Write and Default device commands remain disabled.",
        "- The [tally coordinate trace](evidence/ucp306-tally-coordinates-v1.json) maps "
        "Tallies X/Y to 11-bit layout fields. Offline edits accept values that fit the 11-bit field. "
        "The stock widget also receives a 100-valued numeric parameter, whose interaction with text entry remains unverified.",
        "- The [tally size trace](evidence/ucp306-tally-size-trace.json) records the "
        "displayed size conversion. Offline layout edits support values 1 through 64. "
        "Physical rendering remains unverified.",
        "- The [VFA meter, colour and setup trace](evidence/ucp306-vfa-meter-colour-setup-trace.json) "
        "records constructor callbacks, register synchronization and model visibility. "
        "Auto Save remains disabled. Demo cycle baselines outside the stock menu are rejected.",
        "- The [scaler trace](evidence/ucp306-scaler-read-trace.json) distinguishes SD input "
        "and output aspect fields. The aspect preview selectors change local preview geometry. They remain disabled "
        "in the hardware-control interface. The [preview trace](evidence/ucp306-kpa-preview-v1.json) "
        "supplies local selector choices for the offline fixture.",
        "- The KPA-family fixture computes input, source crop and output bounds from the "
        "native mode tables. The [rectangle comparison](evidence/ucp306-kpa-rectangles-check-v1.json) "
        "covers 178,920 input/output/aspect/scaling combinations against an isolated "
        "ARM helper. Fill bounds may extend outside the output raster. Physical "
        "rendering and device behavior remain unverified.",
        "- The [preview synchronization check](evidence/ucp306-kpa-preview-sync-check-v1.json) "
        "compares all 256 output selector dispatch cases with isolated stock ARM code. "
        "The fixture synchronizes local selectors from the selected input lock and format. "
        "Unknown input uses the native fallback index. Out-of-range output selections retain "
        "the previous local value.",
        "- The [HDMI range trace](evidence/ucp306-hdmi-range-trace.json) places RGB and "
        "YCbCr range bits at 0x30. The [VFA loop trace](evidence/ucp306-vfa-loop-trace.json) "
        "limits the HDMI loop groups to MDA and MDB.",
        "- The [VFA HDMI output trace](evidence/ucp306-vfa-hdmi-output-trace-v1.json) "
        "maps the four MDA/MDB type and source selectors to shared bytes at 0x20–0x23. "
        "The fixture preserves adjacent bits. The fifth source label and hardware behavior remain unverified.",
        "- The [VFA layout aspect trace](evidence/ucp306-vfa-layout-aspects-v1.json) "
        "maps HD and SD input aspect selectors to two-bit fields in each staged window. "
        "The local fixture preserves other fields and rejects unknown codes. Stock validation "
        "can copy staged records across windows. No persistent writes are enabled.",
        "- The [GPI trace](evidence/ucp306-vfa-gpi-trace.json) resolves the "
        "visible model flags, numeric menu and full-byte write. Electrical functions "
        "and firmware behavior remain unverified, so editing stays disabled.",
        "- The [KPA genlock source trace](evidence/ucp306-kpa-genlock-source-trace.json) "
        "shows that the stock radio group is hidden for supported KPA-family models. "
        "The former fixture action has been removed.",
        "- The [identity reader trace](evidence/ucp306-identity-reader-v1.json) records "
        "decimctl's separate 16-byte EEPROM name read. Optional local EEPROM snapshots "
        "provide read-only Companion feedback. The UCP write transport remains unverified.",
        "- The [Custom Name trace](evidence/ucp306-custom-name-trace.json) resolves "
        "the staged edit and commit callbacks. Identity storage, wire address and "
        "persistence remain unverified, so editing stays disabled.",
        "- The [HDMI input type trace](evidence/ucp306-kpa-hdmi-input-type-trace.json) "
        "decodes KPA/KPB packing and colourimetry as read-only status. The legacy "
        "panel branch skips this display. The native formatter's aspect result gates it.",
        "- The [Converter format and aspect menus](evidence/ucp306-converter-menus-v1.json) recover "
        "the literal CPA/KPA format and aspect choices in constructor order. "
        "Selector indices retain the existing register encodings.",
        "- The [Auto Save trace](evidence/ucp306-auto-save-v1.json) records native "
        "Boolean writes and bit refresh. Applicable panels expose read-only feedback. "
        "Persistence changes remain disabled.",
        "- The [meter span trace](evidence/ucp306-meter-span-v1.json) records the "
        "native vertical span calculation and menu indices. Local edits reject "
        "values requiring column normalization. The names follow geometry.",
        "- The [overlay position check](evidence/ucp306-overlay-position-check-v1.json) "
        "compares the native position clamp across four frame modes. UMD and Status "
        "X/Y names follow geometry and widget placement. Local edits require a frame "
        "mode and reject values that would be clamped.",
        "- The [Size header trace](evidence/ucp306-layout-size-headers-v1.json) aligns "
        "the UMD and Status size selectors with the native Size heading. Local layout "
        "fixtures support their three indexed options. Physical units remain unverified.",
        "- The [tally target table](evidence/ucp306-tally-targets-v1.json) records each "
        "menu option's stock refresh projection. Index 2 can display Border after refresh. "
        "The raw register and fixture selection remain separate.",
        "- The [converter format write trace](evidence/ucp306-converter-format-write-v1.json) "
        "shows stock writes the selected masked byte after a change. The offline fixture "
        "preserves upper bits. Hardware behavior remains unverified.",
        "- The [test pattern trace](evidence/ucp306-test-patterns-v1.json) identifies 54 CPA/VFA "
        "and 58 KPA menu entries. Codes beyond those native menus are rejected. "
        "Physical signal generation remains unverified.",
        "- The [test audio trace](evidence/ucp306-test-audio-v1.json) records the exact "
        "CPA/KPA SDI and HDMI and VFA menu strings and native full-byte writes of the two-bit index. "
        "The offline fixture preserves adjacent bits. Physical audio remains unverified.",
        "- The [converter status trace](evidence/ucp306-converter-status-v1.json) "
        "records the legacy MD-HX/MX-HX formatter and the CPA formatter comparison. "
        "Read-only status uses the panel-specific native mapping.",
        "- The [KPA status trace](evidence/ucp306-kpa-genlock-status-trace.json) "
        "maps SDI, HDMI and Genlock Input Status to read-only feedback. "
        "The [format interpreter](../tools/ucp_kpa_format_trace.py) reproduces the "
        "pinned ARM helper's full locked-input lookup. Unknown locked formats remain unknown.",
        "- The [firmware display trace](evidence/ucp306-firmware-display-trace.json) "
        "shows all three panels reading register bytes 3 and 5 as decimal version components. "
        "Other bytes in the driver's 16-bit fields are excluded from the display.",
        "- The [tally write trace](evidence/ucp306-tally-write-trace.json) records the "
        "stock full-byte write after masking the menu index. The fixture preserves other bits. "
        "The [stock refresh trace](evidence/ucp306-tally-refresh-v1.json) shows that "
        "the visible, idle control receives bit 0 only, even where writes accept two bits. "
        "The fixture reports the full decoded target and a separate read-only stock projection. "
        "OBA's aliased selector has read-only feedback. The [per-model tally table]"
        "(evidence/ucp306-tally-targets-v1.json) records menu indices and masks. "
        "The [native branch evaluation](evidence/ucp306-tally-native-branch-v1.json) "
        "checks all eight flag combinations and four index values without executing UCP.",
        "- The [UMD justification trace](evidence/ucp306-umd-justify-trace.json) "
        "records the model visibility gate and excludes the hidden transmit command.",
        "- The [layout panel trace](evidence/ucp306-layout-panel-trace.json) distinguishes "
        "preview controls, preset parameters and the disabled destructive reset. "
        "The [overlay collision check](evidence/ucp306-layout-overlay-overlap-check-v1.json) "
        "matches the isolated stock helper on 400 generated layouts. The fixture exposes "
        "per-overlay read-only flags. Physical rendering remains unverified.",
        "- The [handler index](evidence/ucp306-handler-semantics.json) contains available "
        "decompiler expressions and hashes. Missing decompilations and mask candidates remain "
        "explicitly unresolved.",
        "", "## Evidence and versions", "",
        "The [local manifest](evidence/ucp-local-manifest.json) identifies one distinct ARM64 "
        "executable, SHA-256 `e8f0e1834360defb9ad6702f333d5f9cddbb9aff21627b702222d2025c7ba900`. "
        "The app and DMG share that executable. The filename says 3.0.6 and the plist says 3.0.2. "
        "Other official versions were not available in the inspected local inventory. "
        "Nested, renamed or inaccessible artifacts remain outside that inventory.",
        "", "The public [synthetic layout fixture](../tests/fixtures/synthetic-layout-4windows.bin) "
        "is a fabricated 512-byte payload. Four 960×540 windows decode at (0,0), (960,0), "
        "(0,540), (960,540). The SPI pin waveform is generated from that payload in its "
        "test; no private capture samples, raw physical configuration or operation IDs "
        "are distributed. This validates offline decoding, not physical output or write support.",
        "", "## One sweep per model and revision", "",
        "Use each prefix row above as a separate run. Work off air with an approved device and "
        "record its firmware, hardware revision, UCP version, serial privately and test setup.",
        "", "1. Record baseline register reads and independent UCP screenshots or output observations. "
        "Keep the original evidence and note unavailable controls.",
        "2. For each safe control, change one setting using the stock UI. Record the label, menu, "
        "before/after bytes and adjacent bits. Skip destructive or persistent actions.",
        "3. Independently read back or verify the visible output. Record any mismatch and "
        "the exact firmware gate. Mark unsupported and ambiguous fields inconclusive.",
        "4. Restore each changed setting to its exact baseline and independently verify restoration. "
        "Stop the sweep if restoration fails. Keep layout bank writes and flash programming out of scope.",
        "5. Submit the prefix, firmware, control, evidence references and result with serials redacted. "
        "Only promote a field after reviewing the evidence for that revision.",
        "", "## Offline reproduction", "",
        "Run `PYTHONPATH=src:. python tools/ucp_parity_report.py --check` to verify the ledger "
        "and this summary. Regenerate both by omitting `--check`. "
        "Run `python -m unittest discover -s tests` with the project and decimctl installed. "
        "Use `decimator-net --fixture-inspect SERIAL image.bin` for a local register image. "
        "Use `decimator-net --fleet-set SERIAL CONTROL VALUE --fleet-fixture image.bin "
        "--fixture-output new.bin` to create a changed copy. Existing output files are never overwritten.",
        "", "Use `decimator-net --control-testable SERIAL --fleet-fixture image.bin` to probe "
        "change, readback and exact restoration on independent in-memory copies. "
        "A fixture-testable result provides no hardware verification.",
        "", "The SPI planner produces offline plans only. Flash programming, whole-bank restore, "
        "live USB writes and remote service changes are outside this checkpoint.",
    ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    ledger = generate(json.loads(INVENTORY.read_text()))
    output = json.dumps(ledger, indent=2) + "\n"
    human = summary(ledger)
    if args.check:
        if OUTPUT.read_text() != output or SUMMARY.read_text() != human:
            raise SystemExit("parity ledger is stale")
    else:
        OUTPUT.write_text(output)
        SUMMARY.write_text(human)


if __name__ == "__main__":
    main()
