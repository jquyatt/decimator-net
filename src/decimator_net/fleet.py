"""UCP model inventory, register diagnostics and verified readback."""

import json
import re
from functools import lru_cache
from pathlib import Path
from .variants import VFA, VFA_OUTPUT_3G, VFA_PANEL_TIMERS, VFA_TEST_PATTERN, has_window_flip, multiview_formats, tally_targets
import decimctl

# UCP 3.0.6 ARM, 24-byte records at VA 0x100e76208, in binary order.
MODELS = {
    prefix: model
    for model, prefixes in (
        ("MD-HX", "CLA CLB CLC CLD CLE"),
        ("MX-HX", "CLF"),
        ("MD-CROSS", "CPA"),
        ("MD-CROSS 2", "CPB CPC CPE"),
        ("MD-LX", "LXA LXB LXC LXD"),
        ("MD-QUAD 3", "MQC"),
        ("DMON-QUAD", "MQD"),
        ("DMON-4S", "MDA MDB"),
        ("DMON-6S", "VFA VFB"),
        ("DMON-12S", "VLA VLB"),
        ("DMON-16S", "VPA VPB"),
        ("DMON-16SL", "MPA MPB"),
        ("12G-CROSS", "KPA KPB"),
        ("MC-DMON-9S", "OAA"),
        ("MC-DMON-QUAD", "OBA"),
    )
    for prefix in prefixes.split()
}


def ucp_register_version(raw):
    """Format the firmware version bytes used by all three stock panels."""
    if len(raw) < 6 or raw[:2] != b"GW":
        raise ValueError("unexpected register signature")
    return f"{raw[3]}.{raw[5]}"


def status(registers, prefix=None):
    raw = bytes(registers)
    if raw[:2] != b"GW":
        raise ValueError("unexpected register signature")
    result = {
        "register_version": ucp_register_version(raw),
        "raw_registers_hex": raw.hex(),
    }
    if isinstance(registers, decimctl.protocol.VFA_Registers):
        result["multiview"] = {
            "enabled": (raw[0x31] & 31) == 0,
            "output_select_code": int(registers.OutputSelect) & 15,
            "format_code": raw[0x32] & 31,
            "reference_code": raw[0x33] & 7,
            "window_count_code": raw[0x35] & 15,
            "layout_code": raw[0x36] & 31,
        }
    else:
        result["inputs"] = [
            {"locked": bool(getattr(registers, f"Input{i}Locked")),
             "display": str(getattr(registers, f"Input{i}Status"))}
            for i in range(1, 4 if hasattr(registers, "Input3Locked") else 3)
        ]
        for index, item in enumerate(result["inputs"], 1):
            native = native_converter_input(prefix, raw, index)
            if native is not None:
                item.update(display=native["display"], locked=native["locked"])
    return result


def register_snapshot(device, registers, required):
    """Read the full FPGA space when the driver's typed view ends early."""
    raw = bytes(registers)
    if len(raw) < required:
        raw = bytes(device.raw_registers)
    if len(raw) < required or raw[:2] != b"GW":
        raise RuntimeError("truncated or invalid register snapshot")
    return raw


def scan():
    from .cli import decoded

    for manufacturer, description, serial_bytes in decimctl.list_devices():
        serial = decoded(serial_bytes)
        prefix = serial[:3]
        model = MODELS.get(prefix)
        if not model or not serial or (
            "decimator" not in decoded(manufacturer).lower() and decoded(description) != model
        ):
            continue
        yield read_fleet_device(serial, decoded(description))


def read_fleet_device(serial, description):
    """Read one discovered identity with no write operations."""
    from .cli import decoded

    prefix = serial[:3]
    row = {"model": MODELS[prefix], "serial": serial, "usb_description": description}
    if prefix.encode() not in decimctl._SERIAL_PREFIX_TO_TYPE:
        row["status"] = "identity_only"
    else:
        try:
            with decimctl.Device(serial=serial) as device:
                if decoded(device.serial) != serial:
                    raise RuntimeError("USB serial mismatch")
                registers = device.registers
                row.update(status(registers, prefix))
                raw = register_snapshot(device, registers, 0x200)
                row["raw_registers_hex"] = raw.hex()
                row["controls"] = decode_controls(prefix, raw)
            row["status"] = "read"
        except Exception as exc:
            row.update(status="error", error=f"{type(exc).__name__}: {exc}")
    return row


def run():
    try:
        rows = list(scan())
    except Exception as exc:
        print(json.dumps({"discovery_error": str(exc), "devices": []}))
        return 1
    print(json.dumps({"devices": rows}))
    return int(not rows or any(row["status"] == "error" for row in rows))


# KPA offsets follow UCP event handlers. Its ctypes fields after 0x27 drift by one.
CONVERTERS = frozenset("CLA CLB CLC CPA CPB CPC".split())
CPA_SCALERS = CONVERTERS | {"CPE"}
KPA_FAMILY = frozenset("CLD CLE CLF KPA KPB".split())
KPA_LEGACY = frozenset({"CLD", "CLE", "CLF"})
CPA_STATUS = CPA_SCALERS | frozenset({"LXA", "LXB", "LXC", "LXD"})
MULTIVIEWERS = frozenset(VFA)
VFA_UMD_JUSTIFY = MULTIVIEWERS - {"MDA", "MDB", "MPA", "MPB"}
CONTROLS = {
    "psf-input": (CPA_SCALERS | KPA_FAMILY, 0x20, 1),
    "output-3g-b": (CPA_SCALERS | KPA_FAMILY, 0x2c, 1),
    "flip-horizontal": (CPA_SCALERS | KPA_FAMILY, 0x2d, 1),
    "flip-vertical": (CPA_SCALERS | KPA_FAMILY, 0x2d, 2),
}


SCALERS = CPA_SCALERS | KPA_FAMILY
SOURCES = {"sdi": 0, "hdmi": 1, "scaler": 2}
FIELDS = {
    name: (prefixes, address, mask, {"off": 0, "on": mask})
    for name, (prefixes, address, mask) in CONTROLS.items()
}
FIELDS.update({
    "multiview-reference": (MULTIVIEWERS, 0x33, 0x07,
                            {"free-run": 0, "1": 1, "2": 3, "3": 5, "4": 7}),
    "multiview-audio": (MULTIVIEWERS, 0x37, 0x0f, {str(i+1): i for i in range(16)}),
    "audio-source-id": (MULTIVIEWERS, 0x37, 0x30,
                        {"off": 0, "five-seconds": 0x10, "always": 0x20}),
    "tally-transparency": (MULTIVIEWERS, 0x6f, 0x03, {"0": 3, "25": 2, "50": 1}),
    "window-count": (MULTIVIEWERS, 0x35, 15, {str(i+1): i for i in range(16)}),
    "layout": (MULTIVIEWERS, 0x36, 31, {str(i+1): i for i in range(32)}),
    "fullscreen-scaled": (MULTIVIEWERS, 0x34, 1, {"off": 0, "on": 1}),
    "umd-justify": (VFA_UMD_JUSTIFY, 0x62, 3, {"centre": 0, "left": 1, "right": 2}),
    "input-format": (MULTIVIEWERS, 0x50, 3, {"off": 0, "five-seconds": 1, "always": 2}),
    "sdi-output": (SCALERS, 0x31, 3, SOURCES),
    "hdmi-output": (SCALERS, 0x32, 3, SOURCES),
    "scaler-source": (SCALERS, 0x33, 1, {"sdi": 0, "hdmi": 1}),
    "scaler-reference": (SCALERS, 0x33, 6,
                         {"source": 0, "free-run": 2, "sdi": 4, "hdmi": 6}),
    "genlock": ({"KPA", "KPB"}, 0x33, 0x18, {"off": 0, "if-present": 8, "always": 16}),
})


FIELDS.update({
    "test-pattern-enable": (VFA_TEST_PATTERN, 0x0e, 1, {"off": 0, "on": 1}),
    "test-pattern": (VFA_TEST_PATTERN, 0x0e, 0x7e, {str(i+1): i << 1 for i in range(54)}),
    "test-audio": (VFA_TEST_PATTERN, 0x0f, 3,
                   {"off": 0, "tone": 1, "mixed": 2, "split": 3}),
})
# The VFA selector is separate from the converter control at 0x2c.
FIELDS["vfa-output-3g-b"] = (VFA_OUTPUT_3G, 0x58, 1, {"off": 0, "on": 1})

VFA_AUDIO_METERS = MULTIVIEWERS - {"MPA", "MPB"}
FIELDS.update({
    "meter-combination": (VFA_AUDIO_METERS, 0x7c, 0x06,
                          {"bar-and-float": 6, "bar": 2, "float": 4}),
    "meter-transparency": (VFA_AUDIO_METERS, 0x7c, 0x18, {"0": 24, "25": 16, "50": 8}),
    "meter-show-scale": (VFA_AUDIO_METERS, 0x7c, 1, {"off": 0, "on": 1}),
    "meter-scale": (VFA_AUDIO_METERS, 0x7c, 0xe0,
                    {name: index << 5 for index, name in enumerate(
                        ("aes-ebu", "vu", "extended-vu", "bbc", "ebu", "din", "nordic"))}),
    "meter-bar-ballistics": (VFA_AUDIO_METERS, 0x7d, 3, {"vu": 0, "iec1": 1, "iec2": 2}),
    "meter-float-ballistics": (VFA_AUDIO_METERS, 0x7d, 0x0c, {"vu": 0, "iec1": 4, "iec2": 8}),
    "meter-reference-level": (VFA_AUDIO_METERS, 0x7d, 0x30, {"-20": 0, "-18": 16, "-15": 32}),
})


# UCP labels these as magnitudes in -dBFS and stores half-decibel units.
METER_THRESHOLDS = {f"{code / 2:g}": code for code in range(201)}
FIELDS.update({
    "meter-yellow-start": (VFA_AUDIO_METERS, 0x7e, 0xff, METER_THRESHOLDS),
    "meter-green-start": (VFA_AUDIO_METERS, 0x7f, 0xff, METER_THRESHOLDS),
})


# Auto Save can affect persistence. Expose its state for inspection only.
AUTO_SAVE_REGISTERS = {
    **{prefix: 0x2f for prefix in CPA_SCALERS | KPA_FAMILY | {"LXA", "LXB", "LXC", "LXD"}},
    **{prefix: 0x5e for prefix in VFA_PANEL_TIMERS},
}


PANEL_TIMEOUTS = {label: code for code, label in enumerate(
    ("5s", "15s", "30s", "1m", "5m", "10m", "30m", "never")
)}
FIELDS.update({
    "lcd-off-time": (VFA_PANEL_TIMERS, 0x5a, 7, PANEL_TIMEOUTS),
    "return-to-status-time": (VFA_PANEL_TIMERS, 0x5b, 7, PANEL_TIMEOUTS),
    "auto-save": (VFA_PANEL_TIMERS, 0x5e, 1, {"off": 0, "on": 1}),
    "demo-cycle-type": (VFA_PANEL_TIMERS, 0x5c, 3,
                        {"none": 0, "output-select": 1, "windows": 2, "layouts": 3}),
    "demo-cycle-time": (VFA_PANEL_TIMERS, 0x5d, 0xff, {str(i+1): i for i in range(256)}),
})


VFA_HDMI_TYPES = {
    "dvi": 0, "rgb-2ch": 1, "ycbcr444-2ch": 2, "ycbcr422-2ch": 3,
    "rgb-8ch": 4, "ycbcr444-8ch": 5, "ycbcr422-8ch": 6,
}
VFA_HDMI_OUTPUTS = frozenset({"MDA", "MDB"})
FIELDS["hdmi-type"] = (MULTIVIEWERS - {"MDA", "MDB", "OAA", "OBA"}, 0x30, 7, VFA_HDMI_TYPES)
FIELDS["converter-hdmi-type"] = (SCALERS, 0x30, 7, VFA_HDMI_TYPES)
FIELDS["overlay-target"] = ((CPA_SCALERS - {"CLA", "CLB", "CLC"}) | {"CLD", "CLE", "CLF"}, 0x34, 3,
                            {"sdi": 0, "hdmi": 1, "scaler": 2, "none": 3})
FIELDS.update({
    "no-signal-background": (SCALERS, 0x44, 7, {c: i for i, c in enumerate(
        ("black", "blue", "green", "cyan", "red", "magenta", "yellow", "white"))}),
    "converter-format": (SCALERS, 0x22, 0x3f, {str(i): i for i in range(28)}),
    "recognise-psf": (SCALERS, 0x20, 1, {"off": 0, "on": 1}),
    "horizontal-filter": (SCALERS, 0x2a, 7,
                          {"auto": 0, "none": 4, "low": 5, "medium": 6, "high": 7}),
    "output-loop": (SCALERS, 0x2b, 1, {"off": 0, "on": 1}),
    "converter-test-enable": (SCALERS, 0x80, 1, {"off": 0, "on": 1}),
    "converter-test-pattern": (SCALERS, 0x81, 0x3f, {str(i): i for i in range(54)}),
    "sdi-test-audio": (SCALERS, 0x82, 3, {str(i): i for i in range(4)}),
    "hdmi-test-audio": (SCALERS, 0x83, 3, {str(i): i for i in range(4)}),
})
for name, address, count in (("sd-to-sd-aspect", 0x23, 31), ("sd-to-hd-aspect", 0x24, 11),
                             ("hd-to-sd-aspect", 0x25, 11), ("hd-to-hd-aspect", 0x26, 3)):
    FIELDS[name] = (CPA_SCALERS, address, 31, {str(i): i for i in range(count)})

# Paired selectors share nibbles in the audio routing registers.
AUDIO_ROUTING = CPA_SCALERS | KPA_FAMILY
AUDIO_PAIR_CODES = {f"group-{i//2+1}-pair-{i%2+1}": i for i in range(8)} | {"off": 8}
for output, count, base in (("sdi", 8, 0x3a), ("hdmi", 4, 0x38)):
    for index in range(count):
        shift = 4 * (index % 2)
        FIELDS[f"{output}-audio-pair-{index+1}"] = (
            AUDIO_ROUTING, base + index//2, 15 << shift,
            {label: code << shift for label, code in AUDIO_PAIR_CODES.items()}
        )

# 12G-CROSS colour-space radio groups. Related checkboxes remain unresolved.
for name, address, mask, high in (
    ("sdi-input-3g-colour", 0x20, 2, "2020"),
    ("sdi-input-6g-colour", 0x20, 4, "2020"),
    ("hdmi-input-3g-colour", 0x21, 1, "2020"),
    ("hdmi-input-6g-colour", 0x21, 2, "2020"),
    ("sdi-output-3g-colour", 0x70, 1, "2020"),
    ("sdi-output-6g-colour", 0x70, 2, "2020"),
    ("hdmi-output-3g-colour", 0x71, 1, "2020"),
    ("hdmi-output-6g-colour", 0x71, 2, "2020"),
    ("tpg-3g-colour", 0x72, 1, "2020"),
    ("tpg-6g-colour", 0x72, 2, "2020"),
):
    FIELDS[name] = (KPA_FAMILY, address, mask, {"709": 0, high: mask})
FIELDS["hdmi-input-vesa-colour"] = (KPA_FAMILY, 0x21, 0x0c,
                                   {"601": 0, "709": 4, "2020": 8})
for name, address, mask in (
    ("sdi-input-3g-colour", 0x20, 0x20), ("sdi-input-6g-colour", 0x20, 0x40),
    ("hdmi-input-3g-colour", 0x21, 0x10), ("hdmi-input-6g-colour", 0x21, 0x20),
    ("hdmi-input-vesa-colour", 0x21, 0x40),
):
    FIELDS[name+"-use-always"] = (KPA_FAMILY, address, mask, {"off": 0, "on": mask})
for name, mask in (("hdmi-rgb-range", 0x10), ("hdmi-ycbcr-range", 0x20)):
    FIELDS[name] = (KPA_FAMILY, 0x30, mask, {"limited": 0, "full": mask})
for output_index in range(4):
    address = 0x20 + output_index
    FIELDS[f"hdmi-{output_index+1}-type"] = (
        VFA_HDMI_OUTPUTS, address, 0x38, {name: code << 3 for name, code in VFA_HDMI_TYPES.items()}
    )
    FIELDS[f"hdmi-{output_index+1}-source"] = (
        VFA_HDMI_OUTPUTS, address, 7, {"1": 0, "2": 1, "3": 2, "4": 3, "multiview": 4}
    )
FIELDS["loop-1-to-2"] = (VFA_HDMI_OUTPUTS, 0x24, 1, {"off": 0, "on": 1})
FIELDS["loop-3-to-4"] = (VFA_HDMI_OUTPUTS, 0x24, 2, {"off": 0, "on": 2})


VFA_COLOURS = ("black", "blue", "green", "cyan", "red", "magenta", "yellow", "white")
SOLID_COLOURS = {colour: code for code, colour in enumerate(VFA_COLOURS)}
GRATICULE_ASPECTS = ("anamorphic", "letterbox", "pillarbox")
# Eight bytes in stock VFA preset callback order, as stored in the register buffer.
VFA_GRATICULE_PRESETS = {
    "anamorphic": bytes.fromhex("0a 0a be be 14 14 b4 b4"),
    "letterbox": bytes.fromhex("0a 20 be a7 14 28 b4 a0"),
    "pillarbox": bytes.fromhex("20 0a a7 be 28 14 a0 b4"),
}
VFA_GRATICULE_ALL_LABELS = {
    "anamorphic": "All\nAnamorphic",
    "letterbox": "All\n16:9 LB on 4:3",
    "pillarbox": "All\n4:3 PB on 16:9",
}
GRATICULE_GEOMETRY = tuple(
    f"graticule-{rectangle}-{coordinate}"
    for rectangle in (1, 2)
    for coordinate in ("x-start", "y-start", "x-end", "y-end")
)
HALF_PERCENT = {f"{code / 2:g}": code for code in range(201)}
OVERLAY_COLOURS = {"none": 0}
OVERLAY_COLOURS.update({
    f"{colour}-{transparency}": 8 + 8*group + code
    for group, transparency in enumerate((50, 25, 0))
    for code, colour in enumerate(VFA_COLOURS)
})
FIELDS.update({
    "background-colour": (MULTIVIEWERS, 0x54, 7, SOLID_COLOURS),
    "border-colour": (MULTIVIEWERS, 0x55, 7, SOLID_COLOURS),
})
for name, address in (
    ("umd-foreground", 0x60), ("umd-background", 0x61),
    ("format-foreground", 0x51), ("format-background", 0x52),
    ("outside-safe-action-colour", 0x65), ("safe-action-colour", 0x66),
    ("safe-title-colour", 0x67), ("centre-cross-colour", 0x68),
):
    FIELDS[name] = (MULTIVIEWERS, address, 0x1f, OVERLAY_COLOURS)

# CPA cross and KPA panels use a different graticule register layout.
CONVERTER_GRATICULES = frozenset("CPA CPB CPC CPE CLD CLE CLF KPA KPB".split())
# Literal button captions in the pinned CPA/KPA UCP constructor.
CONVERTER_GRATICULE_LABELS = {
    "anamorphic": "Anamorphic", "letterbox": "16:9 LB a 4:3", "pillarbox": "4:3 PB on 16:9",
}
CONVERTER_GRATICULE_PRESETS = {
    "anamorphic": ((10, 10, 190, 190), (20, 20, 180, 180)),
    "letterbox": ((35, 10, 165, 190), (45, 20, 155, 180)),
    "pillarbox": ((10, 35, 190, 165), (20, 45, 180, 155)),
}
CONVERTER_GRATICULE_FIELDS = {}
for label, address in (("safe-action", 0x50), ("safe-title", 0x55), ("centre-cross", 0x5a)):
    CONVERTER_GRATICULE_FIELDS[label+"-enable"] = (
        CONVERTER_GRATICULES, address, 1, {"off": 0, "on": 1}
    )
    CONVERTER_GRATICULE_FIELDS[label+"-colour"] = (
        CONVERTER_GRATICULES, address, 0x3e,
        {colour: code << 1 for colour, code in OVERLAY_COLOURS.items()}
    )
CONVERTER_GRATICULE_FIELDS["outside-safe-action-colour"] = (
    CONVERTER_GRATICULES, 0x5b, 0x1f, OVERLAY_COLOURS
)
for label, base in (("safe-action", 0x51), ("safe-title", 0x56)):
    for offset, coordinate in enumerate(("x-start", "y-start", "x-end", "y-end")):
        CONVERTER_GRATICULE_FIELDS[label+"-"+coordinate] = (
            CONVERTER_GRATICULES, base+offset, 255, HALF_PERCENT
        )

CONVERTER_PANEL_FIELDS = {
    "text-overlay-enable": (CONVERTER_GRATICULES, 0x45, 1, {"off": 0, "on": 1}),
    "input-format": (CONVERTER_GRATICULES, 0x40, 3,
                     {"off": 0, "twenty-seconds": 1, "always": 2}),
    "no-signal-foreground": (CONVERTER_GRATICULES, 0x43, 7, SOLID_COLOURS),
    "no-signal-background": (CONVERTER_GRATICULES, 0x44, 7, SOLID_COLOURS),
    "meter-style": (CONVERTER_GRATICULES, 0x61, 7, {"vertical": 0, "horizontal": 1}),
    "meter-combination": (CONVERTER_GRATICULES, 0x61, 0x18,
                          {"bar-and-float": 0x18, "bar": 8, "float": 0x10}),
    "meter-transparency": (CONVERTER_GRATICULES, 0x61, 0x60, {"0": 0x60, "25": 0x40, "50": 0x20}),
    "meter-show-scale": (CONVERTER_GRATICULES, 0x61, 0x80, {"off": 0, "on": 0x80}),
    "meter-scale": (CONVERTER_GRATICULES, 0x62, 7,
                    {name: i for i, name in enumerate(
                        ("aes-ebu", "vu", "extended-vu", "bbc", "ebu", "din", "nordic"))}),
    "meter-bar-ballistics": (CONVERTER_GRATICULES, 0x62, 0x18, {"vu": 0, "iec1": 8, "iec2": 16}),
    "meter-float-ballistics": (CONVERTER_GRATICULES, 0x62, 0x60, {"vu": 0, "iec1": 32, "iec2": 64}),
    "meter-reference-level": (CONVERTER_GRATICULES, 0x64, 0x30, {"-20": 0, "-18": 16, "-15": 32}),
    "meter-yellow-start": (CONVERTER_GRATICULES, 0x65, 255, METER_THRESHOLDS),
    "meter-green-start": (CONVERTER_GRATICULES, 0x66, 255, METER_THRESHOLDS),
    "meter-thickness": (CONVERTER_GRATICULES, 0x64, 15, {str(2*(i+1)): i for i in range(16)}),
    "meter-margin": (CONVERTER_GRATICULES, 0x63, 255, HALF_PERCENT),
}
for group in range(4):
    CONVERTER_PANEL_FIELDS[f"meter-group-{group+1}"] = (
        CONVERTER_GRATICULES, 0x60, 1 << group, {"off": 0, "on": 1 << group}
    )
for name, address in (("overlay-foreground", 0x46), ("overlay-background", 0x47),
                      ("format-foreground", 0x41), ("format-background", 0x42)):
    CONVERTER_PANEL_FIELDS[name] = (CONVERTER_GRATICULES, address, 0x1f, OVERLAY_COLOURS)


def fields_for(prefix):
    if prefix in {"LXA", "LXB", "LXC", "LXD"}:
        return {
            "converter-hdmi-type": ({"LXA", "LXB", "LXC", "LXD"}, 0x30, 7, VFA_HDMI_TYPES),
            "output-3g-b": ({"LXA", "LXB", "LXC", "LXD"}, 0x2c, 1, {"off": 0, "on": 1}),
            "lx-output-mode": ({"LXA", "LXB", "LXC", "LXD"}, 0x37, 3,
                               {"auto": 0, "cross": 1, "sdi-both": 2, "hdmi-both": 3}),
        }
    fields = (FIELDS | CONVERTER_GRATICULE_FIELDS | CONVERTER_PANEL_FIELDS
              if prefix in CONVERTER_GRATICULES else FIELDS)
    if prefix in CPA_SCALERS:
        fields = fields | {
            "lcd-off-time": (CPA_SCALERS, 0x35, 7, PANEL_TIMEOUTS),
            "return-to-status-time": (CPA_SCALERS, 0x36, 7, PANEL_TIMEOUTS),
            "auto-save": (CPA_SCALERS, 0x2f, 1, {"off": 0, "on": 1}),
        }
        fields = fields | {"converter-format": (SCALERS, 0x22, 0x1f, {str(i): i for i in range(28)})}
    if prefix in KPA_FAMILY:
        # The KPA panel offers Source, Free Run and SDI IN.
        fields = fields | {
            "auto-save": (KPA_FAMILY, 0x2f, 1, {"off": 0, "on": 1}),
            **{name: (KPA_FAMILY, address, 7, PANEL_TIMEOUTS)
               for name, address in (("lcd-off-time", 0x35), ("return-to-status-time", 0x36))},
            "scaler-reference": (SCALERS, 0x33, 6, {"source": 0, "free-run": 2, "sdi": 4, "hdmi": 6}),
            "converter-format": (SCALERS, 0x22, 0x3f, {str(i): i for i in range(57)}),
            "converter-test-pattern": (SCALERS, 0x81, 0x3f, {str(i): i for i in range(58)}),
            "sd-input-aspect": (SCALERS, 0x23, 3, {str(i): i for i in range(3)}),
            "sd-output-aspect": (SCALERS, 0x24, 3, {str(i): i for i in range(3)}),
            "input-image-aspect": (SCALERS, 0x25, 31, {str(i): i for i in range(28)}),
            "output-image-aspect": (SCALERS, 0x25, 0xe0, {str(i): i << 5 for i in range(5)}),
        }
    if prefix in VFA:
        # The native menu uses the model's window capacity, even though the
        # register field can encode larger values on smaller multiviewers.
        fields = fields.copy()
        for name in ("window-count", "multiview-audio"):
            allowed, address, mask, _ = fields[name]
            fields[name] = (allowed, address, mask, {str(i+1): i for i in range(VFA[prefix][0])})
    return fields


# OBA exposes three menu entries with a one-bit write mask. Its last
# entry aliases Border, so leave that revision out of the writable map.
TALLY_FIELDS = {
    prefix: (0x57, mask, {label.lower().replace(" ", "-"): index
                          for index, label in enumerate(labels)})
    for prefix in VFA
    for labels, mask in [tally_targets(prefix)]
    if labels and len(labels) <= mask + 1
}


@lru_cache(maxsize=1)
def _kpa_formats():
    return json.loads(Path(__file__).with_name("kpa_formats.json").read_text())


def kpa_native_format(low, status):
    """Return the stock KPA format text and aspect code from the ARM trace."""
    if not status & 0x40:
        return "Unlocked ", 0
    table = _kpa_formats()
    code = low | ((status & 1) << 8)
    return tuple(table["entries"][table["rows"][(status >> 1) & 31][code]])


@lru_cache(maxsize=1)
def _vfa_formats():
    return json.loads(Path(__file__).with_name("vfa_formats.json").read_text())


def vfa_native_format(low, high):
    """Decode the stock VFA status formatter's two-byte input."""
    if not 0 <= low <= 255 or not 0 <= high <= 255:
        raise ValueError("expected two status bytes")
    table = _vfa_formats()
    return table["strings"][table["rows"][high & 7][low]]


@lru_cache(maxsize=1)
def _kpa_legacy_formats():
    return json.loads(Path(__file__).with_name("kpa_legacy_formats.json").read_text())


def kpa_legacy_format(low, high):
    """Decode the stock KPA legacy-panel status display."""
    if not 0 <= low <= 255 or not 0 <= high <= 255:
        raise ValueError("expected two status bytes")
    table = _kpa_legacy_formats()
    return table["strings"][table["rows"][high & 31][low]]


def native_converter_input(prefix, raw, number):
    """Return the stock panel's display and lock bit for a converter input."""
    if prefix not in CPA_STATUS | KPA_LEGACY or number not in (1, 2):
        return None
    offset = 0x10 + 2 * (number - 1)
    low, high = raw[offset:offset+2]
    legacy = prefix in KPA_LEGACY
    return {"display": (kpa_legacy_format if legacy else vfa_native_format)(low, high),
            "locked": bool(high & (0x10 if legacy else 0x04)),
            "wire_bytes": bytes((low, high)).hex()}


def kpa_hdmi_input_type(prefix, raw):
    """Decode the stock KPA panel's read-only HDMI packing and colourimetry."""
    if prefix not in ("KPA", "KPB"):
        raise ValueError("unsupported HDMI input type panel")
    status = raw[0x13]
    # The stock panel gates this display on the aspect returned by the
    # native formatter, including its zero-aspect SD and ED cases.
    _, aspect = kpa_native_format(raw[0x12], status)
    if not aspect:
        return None
    value = raw[0x14]
    packing = ("8-bit RGB 4:4:4", "12-bit YCbCr 4:2:2",
               "8-bit YCbCr 4:4:4", "8-bit RGB 4:4:4")[value & 3]
    colour = (" / ITU-R BT.601", " / ITU-R BT.709",
              " / ITU-R BT.2020", "")[(value >> 2) & 3]
    return packing + colour


def decode_controls(prefix, raw):
    values = {}
    if prefix in AUTO_SAVE_REGISTERS:
        values["auto-save"] = "on" if raw[AUTO_SAVE_REGISTERS[prefix]] & 1 else "off"
    if prefix in CPA_STATUS | KPA_LEGACY:
        formatter = kpa_legacy_format if prefix in KPA_LEGACY else vfa_native_format
        for name, offset in (("sdi-input-status", 0x10), ("hdmi-input-status", 0x12)):
            values[name] = formatter(raw[offset], raw[offset+1])
    for name, (prefixes, address, mask, choices) in fields_for(prefix).items():
        if prefix in prefixes:
            values[name] = next((label for label, bits in choices.items()
                                 if raw[address] & mask == bits), None)
    if prefix in VFA_PANEL_TIMERS and raw[0x5c] & 4:
        values["demo-cycle-type"] = None
    if prefix in SCALERS:
        values["motion-detect"] = str(((raw[0x27] & 3) << 8) | raw[0x28])
    if prefix in ("KPA", "KPB"):
        values["hdmi-input-type"] = kpa_hdmi_input_type(prefix, raw)
        for name, offset in (("sdi-input-status", 0x10), ("hdmi-input-status", 0x12),
                             ("genlock-input-status", 0x15)):
            text, _ = kpa_native_format(raw[offset], raw[offset+1])
            values[name] = None if raw[offset+1] & 0x40 and text == "Unlocked " else text
    if prefix in CONVERTER_GRATICULES:
        values["overlay-text"] = raw[0xc0:0xd0].split(b"\0")[0].decode("ascii", "replace")
        geometry = (tuple(raw[0x51:0x55]), tuple(raw[0x56:0x5a]))
        values["graticule-preset"] = next(
            (name for name, preset in CONVERTER_GRATICULE_PRESETS.items() if preset == geometry),
            "custom"
        )
    if prefix in TALLY_FIELDS:
        address, mask, choices = TALLY_FIELDS[prefix]
        values["tally-target"] = next((label for label, bits in choices.items()
                                       if raw[address] & mask == bits), None)
    elif prefix in VFA:
        labels, mask = tally_targets(prefix)
        if labels:
            matches = [label.lower().replace(" ", "-") for index, label in enumerate(labels)
                       if index & mask == raw[0x57] & mask]
            values["tally-target"] = "-or-".join(matches) if matches else None
    if prefix in VFA:
        count = VFA[prefix][0]
        # Stock refresh passes each consecutive byte pair to the formatter.
        for index in range(count):
            offset = 0x10 + 2 * index
            values[f"status-format-{index+1}-bytes"] = bytes(raw[offset:offset+2]).hex()
            values[f"status-format-{index+1}"] = vfa_native_format(raw[offset], raw[offset+1])
        for window in range(count):
            geometry = bytes(raw[0x80+8*window:0x88+8*window])
            values[f"window-{window+1}-graticule-preset"] = next(
                (name for name, data in VFA_GRATICULE_PRESETS.items() if data == geometry),
                "custom"
            )
        geometries = [bytes(raw[0x80+8*i:0x88+8*i]) for i in range(count)]
        values["graticule-all-preset"] = next(
            (name for name, geometry in VFA_GRATICULE_PRESETS.items()
             if all(item == geometry for item in geometries)), "mixed-or-custom"
        )
        umd = int.from_bytes(raw[0x63:0x65], "little") & ((1 << count)-1)
        values["umd-all"] = "off" if umd == 0 else "on" if umd == (1 << count)-1 else "mixed"
        if has_window_flip(prefix):
            for axis, address in (("horizontal", 0x0a), ("vertical", 0x0c)):
                enabled = int.from_bytes(raw[address:address+2], "little") & ((1 << count)-1)
                values["flip-all-"+axis] = ("off" if enabled == 0 else
                                            "on" if enabled == (1 << count)-1 else "mixed")
        for aspect_index, aspect in enumerate(GRATICULE_ASPECTS):
            address = 0x69 + 2*aspect_index
            enabled = int.from_bytes(raw[address:address+2], "little") & ((1 << count) - 1)
            values["graticule-all-"+aspect] = (
                "off" if enabled == 0 else "on" if enabled == (1 << count)-1 else "mixed"
            )
        values["multiview-format"] = dict(multiview_formats(prefix)).get(raw[0x32] & 31)
        selector = raw[0x31] & 31
        values["multiview"] = "off" if selector & 1 else "on" if selector == 0 else None
        values["output"] = str(1+(selector>>1)) if selector & 1 else "multiview" if selector == 0 else None
        for index in range(VFA[prefix][0]):
            key = f"window-{index+1}-"
            values[key+"source"] = str(1 + ((raw[0x38+index//2] >> (4*(index%2))) & 15))
            values[key+"tsl"] = str(raw[0x40+index] & 127)
            values[key+"umd"] = "on" if raw[0x63+index//8] & (1 << (index%8)) else "off"
            for aspect_index, aspect in enumerate(GRATICULE_ASPECTS):
                address = 0x69 + 2*aspect_index + index//8
                values[key+"graticule-"+aspect] = "on" if raw[address] & (1 << (index%8)) else "off"
            for offset, field in enumerate(GRATICULE_GEOMETRY):
                code = raw[0x80 + 8*index + offset]
                values[key+field] = f"{code / 2:g}" if code <= 200 else None
            if has_window_flip(prefix):
                bit = 1 << (index % 8)
                for axis, base in (("horizontal", 0x0a), ("vertical", 0x0c)):
                    values[key+"flip-"+axis] = "on" if raw[base+index//8] & bit else "off"
            if prefix in VFA_AUDIO_METERS:
                for side in ("left", "right"):
                    address, shift, maximum = meter_pair_field(prefix, index, side)
                    code = (raw[address] >> shift) & (3 if maximum == 2 else 15)
                    values[key+"meter-"+side] = str(code) if code <= maximum else None
                    values[key+"meter-"+side+"-raw"] = str(code)
            start = 0x100 + index*16
            values[key+"text"] = raw[start:start+16].split(b"\0")[0].decode("ascii", "replace")
        if prefix in VFA_AUDIO_METERS:
            for side in ("left", "right"):
                codes = [values[f"window-{i+1}-meter-{side}"] for i in range(count)]
                values[f"meter-pairs-{side}-all"] = (
                    codes[0] if all(code == codes[0] for code in codes) else "mixed"
                ) if all(code is not None for code in codes) else None
    return values


def meter_pair_field(prefix, index, side):
    if VFA[prefix][0] in (4, 16):
        return 0x70 + index//2, 4*(index%2) + 2*(side == "right"), 2
    return 0x70 + index, 4*(side == "right"), 4


def meter_buffer_span(prefix):
    """Return the stock meter callback's register range."""
    count = VFA[prefix][0]
    return 0x70, count // 2 if count in (4, 16) else count


def window_field(prefix, name, value):
    match = re.fullmatch(r"window-([1-9]|1[0-6])-(.+)", name)
    if not match or prefix not in VFA:
        raise ValueError("unknown or unsupported control")
    index = int(match[1])-1
    count = VFA[prefix][0]
    if index >= count:
        raise ValueError("window exceeds model capacity")
    field = match[2]
    if field == "graticule-preset":
        if value not in VFA_GRATICULE_PRESETS:
            raise ValueError("unsupported window graticule preset")
        return 0x80 + 8*index, None, VFA_GRATICULE_PRESETS[value]
    if field in GRATICULE_GEOMETRY:
        if value not in HALF_PERCENT:
            raise ValueError("expected a percentage from 0 to 100 in half steps")
        return 0x80 + 8*index + GRATICULE_GEOMETRY.index(field), 0xff, HALF_PERCENT[value]
    if field.startswith("graticule-"):
        if value not in ("on", "off"):
            raise ValueError("invalid graticule enable value")
        aspect = GRATICULE_ASPECTS.index(field.removeprefix("graticule-"))
        bit = 1 << (index % 8)
        return 0x69 + 2*aspect + index//8, bit, bit if value == "on" else 0
    if field in ("meter-left", "meter-right"):
        if prefix not in VFA_AUDIO_METERS:
            raise ValueError("audio meters unavailable on this revision")
        address, shift, maximum = meter_pair_field(prefix, index, field[6:])
        if value not in map(str, range(maximum+1)):
            raise ValueError("invalid meter pair option code")
        mask = 3 if maximum == 2 else 15
        return address, mask << shift, int(value) << shift
    if field in ("flip-horizontal", "flip-vertical"):
        if not has_window_flip(prefix) or value not in ("on", "off"):
            raise ValueError("unsupported window flip or value")
        base = 0x0a if field == "flip-horizontal" else 0x0c
        bit = 1 << (index % 8)
        return base+index//8, bit, bit if value == "on" else 0
    if field == "text":
        if not re.fullmatch(r"[ -~]{0,16}", value):
            raise ValueError("expected up to 16 printable ASCII characters")
        return 0x100+16*index, None, value.encode("ascii").ljust(16, b"\0")
    if field == "source" and value in map(str, range(1, count+1)):
        shift = 4*(index%2)
        return 0x38+index//2, 15 << shift, (int(value)-1) << shift
    if field == "umd" and value in ("on", "off"):
        bit = 1 << (index%8)
        return 0x63+index//8, bit, bit if value == "on" else 0
    if field == "tsl" and value in map(str, range(128)):
        return 0x40+index, 127, int(value)
    raise ValueError("invalid window control value")


def set_control(serial, name, value, *, backend=None):
    from .cli import decoded

    prefix = serial[:3]
    preset = None
    bulk_meter = re.fullmatch(r"meter-pairs-(left|right)-all", name)
    if name == "auto-save":
        raise ValueError("persistent auto-save changes are disabled")
    if name in ("window-count", "multiview-audio") and prefix in VFA and value not in map(str, range(1,VFA[prefix][0]+1)):
        raise ValueError("window selection exceeds model capacity")
    if bulk_meter:
        if prefix not in VFA_AUDIO_METERS:
            raise ValueError("meter pairs unavailable on this revision")
        address, length = meter_buffer_span(prefix)
        maximum = meter_pair_field(prefix, 0, bulk_meter[1])[2]
        if value not in map(str, range(maximum + 1)):
            raise ValueError("invalid meter pair option code")
        mask, bits = None, bytes(length)
    elif name == "graticule-all-preset":
        from .fixture import FixtureBackend

        if prefix not in VFA or value not in VFA_GRATICULE_PRESETS or not isinstance(backend, FixtureBackend):
            raise ValueError("bulk graticule presets require a supported offline fixture")
        address, mask = 0x80, None
        bits = VFA_GRATICULE_PRESETS[value] * VFA[prefix][0]
    elif name == "motion-detect":
        if prefix not in SCALERS - {"LXA", "LXB"} or not re.fullmatch(r"\d{1,4}", value) or not 0 <= int(value) <= 1023:
            raise ValueError("unsupported motion detect level")
        address, mask, bits = 0x27, None, bytes(2)
    elif name == "overlay-text":
        if prefix not in CONVERTER_GRATICULES or not re.fullmatch(r"[ -~]{0,16}", value):
            raise ValueError("expected supported converter and up to 16 printable ASCII characters")
        address, mask, bits = 0xc0, None, value.encode("ascii").ljust(16, b"\0")
    elif name == "graticule-preset":
        if prefix not in CONVERTER_GRATICULES or value not in CONVERTER_GRATICULE_PRESETS:
            raise ValueError("unsupported converter graticule preset")
        preset = CONVERTER_GRATICULE_PRESETS[value]
        address, mask, bits = 0x51, None, bytes(preset[0])
    elif match := re.fullmatch(r"window-([1-9]|1[0-6])-graticule-preset", name):
        index = int(match[1]) - 1
        if prefix not in VFA or index >= VFA[prefix][0] or value not in VFA_GRATICULE_PRESETS:
            raise ValueError("unsupported window graticule preset")
        address, mask, bits = 0x80 + 8*index, None, VFA_GRATICULE_PRESETS[value]
    elif name in ("graticule-all-"+aspect for aspect in GRATICULE_ASPECTS):
        if prefix not in VFA or value not in ("on", "off"):
            raise ValueError("unsupported graticule action or value")
        address = 0x69 + 2*GRATICULE_ASPECTS.index(name.removeprefix("graticule-all-"))
        mask, bits = None, bytes(2)
    elif name in ("flip-all-horizontal", "flip-all-vertical"):
        if prefix not in VFA or not has_window_flip(prefix) or value not in ("on", "off"):
            raise ValueError("unsupported flip action or value")
        address = 0x0a if name.endswith("horizontal") else 0x0c
        mask, bits = None, bytes(2)
    elif name == "umd-all":
        if prefix not in VFA or value not in ("on", "off"):
            raise ValueError("unsupported UMD action or value")
        address, mask, bits = 0x63, None, bytes(2)
    elif name in ("output", "multiview") and prefix in VFA:
        # UCP writes zero for MultiViewer and 2*i+1 for zero-based input i.
        choices = {"multiview": 0, **{str(i+1): 2*i+1 for i in range(VFA[prefix][0])}}
        if name == "multiview":
            choices = {"on": 0, "off": 1}
        if value not in choices:
            raise ValueError("invalid output selector")
        address, mask, bits = 0x31, 31, choices[value]
    elif name == "multiview-format":
        choices = {label: code for code, label in multiview_formats(prefix)} if prefix in VFA else {}
        if value not in choices:
            raise ValueError("unsupported multiview format or revision")
        address, mask, bits = 0x32, 31, choices[value]
    elif name == "tally-target":
        if prefix not in TALLY_FIELDS or value not in TALLY_FIELDS[prefix][2]:
            raise ValueError("unsupported tally target or revision")
        address, mask, choices = TALLY_FIELDS[prefix]
        bits = choices[value]
    elif name in fields_for(prefix):
        prefixes, address, mask, choices = fields_for(prefix)[name]
        if prefix not in prefixes or value not in choices:
            raise ValueError("unsupported control, revision or value")
        bits = choices[value]
    else:
        address, mask, bits = window_field(prefix, name, value)
    model = MODELS[prefix]
    if backend is None:
        raise ValueError("fleet writes require an offline fixture; hardware verification is pending")
    matches = [decoded(desc) for _, desc, sn in backend.list_devices()
               if decoded(sn) == serial]
    if matches != [model]:
        raise ValueError("expected one USB device with matching serial and model")
    with backend.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != model:
            raise RuntimeError("opened USB identity mismatch")
        registers = device.registers
        layout = (decimctl.protocol.VFA_Registers if prefix in MULTIVIEWERS else
                  decimctl.protocol.CPA_HX_V2_Registers if prefix == "CLD" else
                  decimctl.protocol.KPA_Registers if prefix in KPA_FAMILY else
                  decimctl.protocol.CPA_LX_Registers if prefix.startswith("LX") else
                  decimctl.protocol.CPA_Registers)
        if type(registers) is not layout or bytes(registers)[:2] != b"GW":
            raise RuntimeError("unexpected register layout or signature")
        size = len(bits) if mask is None else 1
        required = max(address + size, 0x5a if preset is not None else 0)
        meter_buffer = bool(bulk_meter)
        if meter_buffer:
            buffer_start, buffer_size = meter_buffer_span(prefix)
            required = max(required, buffer_start + buffer_size)
        if name.startswith("window-") and any(name.endswith("-"+field) for field in GRATICULE_GEOMETRY):
            required = max(required, (address ^ 2) + 1)
        if prefix in CONVERTER_GRATICULES and name in CONVERTER_GRATICULE_FIELDS:
            if name.endswith(("-x-start", "-y-start", "-x-end", "-y-end")):
                required = max(required, address + 3 if name.endswith("-start") else address + 1)
        if getattr(backend, "strict_restore", False):
            required = max(required, 0x200)
        snapshot = register_snapshot(device, registers, required)
        before = snapshot[address:address+size]
        if len(before) != size:
            raise RuntimeError("truncated register snapshot")
        if bulk_meter and decode_controls(prefix, snapshot).get(name) in (None, "mixed"):
            raise ValueError("mixed or unmapped meter baseline cannot be restored by a bulk action")
        if name == "graticule-all-preset" and decode_controls(prefix, snapshot).get(name) not in VFA_GRATICULE_PRESETS:
            raise ValueError("mixed or custom graticule baseline cannot be restored by a bulk preset")
        if name == "demo-cycle-type" and before[0] & 4:
            raise ValueError("demo cycle baseline is outside the stock menu")
        if getattr(backend, "strict_restore", False) and name in fields_for(prefix):
            _, _, field_mask, choices = fields_for(prefix)[name]
            if before[0] & field_mask not in choices.values():
                raise ValueError("baseline value is outside the mapped menu; exact restore is unavailable")
        if getattr(backend, "strict_restore", False):
            decoded = decode_controls(prefix, snapshot)
            initial = decoded.get(name)
            aggregate = (name == "umd-all" or name.startswith(("graticule-all-", "flip-all-"))
                         or name == "graticule-preset" or name.endswith("-graticule-preset")
                         or bool(bulk_meter))
            if name in decoded and (initial is None or (aggregate and initial in ("mixed", "custom"))):
                raise ValueError("baseline value is outside the mapped menu; exact restore is unavailable")
            if name == "multiview" and before[0] & 31 not in (0, 1):
                raise ValueError("baseline output selection requires the output control for exact restore")
            if name.endswith("-text") or name == "overlay-text":
                if initial is None or initial.encode("ascii", "replace").ljust(size, b"\0") != before:
                    raise ValueError("text baseline cannot be restored exactly")
        if preset is not None:
            second_before = snapshot[0x56:0x5a]
            if len(second_before) != 4:
                raise RuntimeError("truncated register snapshot")
            second_after = bytes(preset[1])
        if name.startswith("window-") and any(name.endswith("-"+field) for field in GRATICULE_GEOMETRY):
            offset = (address - 0x80) % 8
            partner_address = address ^ 2
            partner = snapshot[partner_address]
            if (offset % 4 < 2 and bits + 20 > partner or
                    offset % 4 >= 2 and partner + 20 > bits):
                raise ValueError("graticule start and end must be at least 10 percent apart")
        if prefix in CONVERTER_GRATICULES and name in CONVERTER_GRATICULE_FIELDS:
            if name.endswith(("-x-start", "-y-start", "-x-end", "-y-end")):
                start = name.endswith("-start")
                partner = snapshot[address + (2 if start else -2)]
                if (start and bits + 20 > partner) or (not start and partner + 20 > bits):
                    raise ValueError("graticule start and end must be at least 10 percent apart")
        if name == "multiview" and value == "off" and before[0] & 1:
            bits = before[0] & 31
        if name == "motion-detect":
            level = int(value)
            after = bytes([(before[0] & 0xfc) | (level >> 8), level & 255])
        elif bulk_meter:
            updated = bytearray(before)
            for index in range(VFA[prefix][0]):
                offset, shift, maximum = meter_pair_field(prefix, index, bulk_meter[1])
                field_mask = (3 if maximum == 2 else 15) << shift
                i = offset - address
                updated[i] = (updated[i] & ~field_mask) | (int(value) << shift)
            after = bytes(updated)
        else:
            after = bits if mask is None else bytes([(before[0] & ~mask) | bits])
        if name == "umd-all" or (name != "graticule-all-preset" and name.startswith(("graticule-all-", "flip-all-"))):
            active_mask = (1 << VFA[prefix][0]) - 1
            current = int.from_bytes(before, "little")
            updated = current | active_mask if value == "on" else current & ~active_mask
            after = updated.to_bytes(2, "little")
        if before != after:
            if meter_buffer:
                device.fpga_write_bytes(buffer_start, after)
            else:
                device.fpga_write_bytes(address, after)
        if preset is not None and second_before != second_after:
            device.fpga_write_bytes(0x56, second_after)
        observed = register_snapshot(device, device.registers, required)
        if meter_buffer and observed[buffer_start:buffer_start+buffer_size] != after:
            raise RuntimeError("meter buffer readback mismatch")
        if observed[:2] != b"GW" or observed[address:address+size] != after:
            raise RuntimeError("register readback mismatch")
        if preset is not None and observed[0x56:0x5a] != second_after:
            raise RuntimeError("graticule title readback mismatch")
        return {"serial": serial, "model": model, "control": name,
                "value": value, "changed": before != after or
                (preset is not None and second_before != second_after)}
