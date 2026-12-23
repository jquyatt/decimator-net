"""Offline UCP control session for Companion. Never opens a device."""

import argparse
from datetime import datetime, timezone
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from math import gcd
from pathlib import Path
import re
import threading

from . import fleet
from .fixture import FixtureBackend
from .converter_geometry import input_rectangle, output_rectangle, source_rectangle, preview_svg
from .converter_preview_sync import synchronized_indices
from .layout import (decode_geometry, encode_geometry, decode_tally_fields, encode_tally_fields,
                     overlay_overlap_flags,
                     tally_fields, decode_layout_fields, encode_layout_fields)
from .layout_catalog import LayoutCatalog, SELECTORS, MODES, SLOTS

KPA_STATUS_FIELDS = frozenset(("hdmi-input-type", "sdi-input-status", "hdmi-input-status",
                               "genlock-input-status"))

LAYOUT_EDGES = ("left", "right-inclusive", "top", "bottom-inclusive")
# Constructor and refresh order in 3.0.6. Width and height are stored
# as inclusive end coordinates by the layout serializer.
LAYOUT_GEOMETRY = {
    "x": ("X", "0x1006b4790"),
    "y": ("Y", "0x1006b4804"),
    "width": ("Width", "0x1006b4878"),
    "height": ("Height", "0x1006b48ec"),
    "border-x": ("Border X", "0x1006b4960"),
    "border-y": ("Border Y", "0x1006b49d4"),
}
LAYOUT_PREVIEW = {"layout-show-border": ("Show Border", "0x1006b5a88"),
                  "layout-show-aspect": ("Show Aspect", "0x1006b5ae4")}
LAYOUT_INPUT_ASPECT = "layout-show-input-aspect"
LAYOUT_COLUMNS = {"left-x": ("Left X", "window-4c", "0x1006b575c", 0),
                  "right-x": ("Right X", "window-50", "0x1006b57d0", 0),
                  "bar-width": ("Bar Width", "window-58", "0x1006b58b8", 1)}
LAYOUT_ASPECTS = {
    "hd-in-aspect": ("HD In Aspect", "window-10", "0x1006b4ba8", ("16:9", "FILL")),
    "sd-in-aspect": ("SD In Aspect", "window-11", "0x1006b4c10", ("16:9", "FILL", "4:3")),
}
LAYOUT_UNLABELED = {
    "1c": "0x1006b4de8", "20": "0x1006b4e64", "24": "0x1006b4ef8",
    "28": "0x1006b5090", "2c": "0x1006b510c", "30": "0x1006b51a0",
    "54": "0x1006b5844", "59": "0x1006b5998",
}
LAYOUT_UNLABELED_OPTIONS = {"24": ("8", "16", "32"), "30": ("8", "16", "32"),
                            "59": tuple(str(i * 50) for i in range(1, 17))}
LAYOUT_SIZE = {
    "umd-size": ("window-24", "0x1006b4ef8", "UMDs"),
    "status-size": ("window-30", "0x1006b51a0", "Status"),
}
LAYOUT_SIZE_OPTIONS = ("8", "16", "32")
LAYOUT_METER_FIELDS = {
    "meter-y": ("window-54", "0x1006b5844", "text"),
    "meter-span": ("window-59", "0x1006b5998", "select"),
}
LAYOUT_METER_SPANS = tuple(str(50 * i) for i in range(1, 17))
LAYOUT_OVERLAY_POSITIONS = {
    "umd-x": ("window-1c", "0x1006b4de8", "UMDs", "X"),
    "umd-y": ("window-20", "0x1006b4e64", "UMDs", "Y"),
    "status-x": ("window-28", "0x1006b5090", "Status", "X"),
    "status-y": ("window-2c", "0x1006b510c", "Status", "Y"),
}



@lru_cache(maxsize=6)
def converter_preview_controls(prefix=None):
    evidence = json.loads(Path(__file__).with_name("kpa_preview.json").read_text())
    controls = evidence["controls"]
    refresh = evidence["refresh"]
    if prefix in refresh["compact_prefixes"]:
        controls = {field: {**control, "items": [
            {"value": str(i), "label": label}
            for i, label in enumerate(refresh[labels])]}
            for (field, control), labels in zip(controls.items(),
                ("compact_input_labels", "compact_output_labels"))}
    return controls


def converter_preview_state(settings, prefix, raw):
    controls = converter_preview_controls(prefix)
    evidence = json.loads(Path(__file__).with_name("kpa_preview.json").read_text())["refresh"]
    table = evidence["geometry_tables"]["compact" if prefix in evidence["compact_prefixes"] else "full"]
    records = {field: table[int(value)].copy() for field, value in settings.items()}
    aspect = raw[0x25] & 31
    input_mode = records["output-mode-preview-input"]
    output_mode = records["output-mode-preview-output"]
    ratios = evidence["input_aspect_ratios"]
    input_bounds = input_rectangle(input_mode, aspect, ratios)
    source_bounds = source_rectangle(input_mode, output_mode, aspect, raw[0x25] >> 5, ratios)
    output_bounds = output_rectangle(input_mode, output_mode, aspect, raw[0x25] >> 5, ratios)
    return {"settings": settings.copy(),
            "labels": {field: next(item["label"] for item in controls[field]["items"]
                                    if item["value"] == value)
                       for field, value in settings.items()},
            "native_mode_records": records,
            "input_rectangle": input_bounds, "source_rectangle": source_bounds,
            "output_rectangle": output_bounds,
            "svg": preview_svg(input_mode, output_mode, input_bounds, source_bounds, output_bounds),
            "scope": "local preview rectangles; physical rendering unverified"}


def converter_preview_rows(settings, prefix, raw, automatic=False):
    rows = [{"field": field, "label": "Preview · " + control["label"],
             "ucp_label": control["label"], "ucp_site": control["site"],
             "type": "select", "value": settings[field], "editable": True,
             "fixture_testable": True,
             "options": [{"value": item["value"], "label": item["label"]} for item in control["items"]]}
            for field, control in converter_preview_controls(prefix).items()]
    rows.append({"field": "aspect-preview", "label": "Automatic mode preview",
                 "ucp_label": None, "ucp_site": "0x1006d1870",
                 "type": "select", "value": str(int(automatic)), "editable": True,
                 "fixture_testable": True,
                 "options": [{"value": "0", "label": "Off"}, {"value": "1", "label": "On"}]})
    preview = converter_preview_state(settings, prefix, raw)
    for side in ("input", "source", "output"):
        rectangle = preview[side + "_rectangle"]
        for edge in ("left", "top", "right_inclusive", "bottom_inclusive"):
            rows.append({"field": f"preview-{side}-" + edge.replace("_", "-"),
                         "label": f"Preview {side} · " + edge.replace("_", " "),
                         "ucp_label": None, "ucp_site": "0x1006e272c",
                         "type": "text", "value": str(rectangle[edge]) if rectangle else "unavailable",
                         "editable": False, "fixture_testable": False, "options": []})
    return rows

def layout_frame_width(mode):
    if type(mode) is not int or not 0 <= mode < len(MODES):
        return None
    return int(MODES[mode].split("x")[0])


def normalize_columns(fields, mode):
    """Apply the stock 0x1006b121c column adjustments to one window."""
    width = layout_frame_width(mode)
    if width is None:
        raise ValueError("unknown layout mode")
    height = int(MODES[mode].split("x")[1])
    limit = (8, 10, 13, 15)[mode]
    result = fields.copy()
    code = min(fields["window-59"], limit)
    result["window-59"] = code
    span = (code + 1) * 50
    extent = fields["window-58"] * 8 + 46
    mask = 0xffffffff
    left_end = (fields["window-4c"] + extent - 1) & mask
    right_limit = (fields["window-50"] - extent + 1) & mask
    if left_end > right_limit:
        right = (left_end + extent) & mask
        result["window-50"] = right
        if right >= width:
            result["window-4c"] = (width - 2*extent) & mask
            result["window-50"] = width - 1
    if ((fields["window-54"] + span) & mask) > height:
        result["window-54"] = height - span
    return result


def normalize_overlay_positions(fields, mode):
    """Project the native layout position clamp for the two overlay rectangles."""
    if type(mode) is not int or not 0 <= mode < len(MODES):
        raise ValueError("an explicit layout frame mode is required")
    width, height = map(int, MODES[mode].split("x"))
    result = fields.copy()
    for x_key, y_key, size_key, unit in (
        ("window-1c", "window-20", "window-24", 128),
        ("window-28", "window-2c", "window-30", 128),
    ):
        size = 1 << fields[size_key]
        span_x, span_y = unit * size, 8 * size
        if fields[x_key] + span_x > width:
            result[x_key] = (width - span_x) & 0xffffffff
        if fields[y_key] + span_y > height:
            result[y_key] = (height - span_y) & 0xffffffff
    return result


def overlay_positions_valid(fields, mode):
    return mode is not None and normalize_overlay_positions(fields, mode) == fields


def columns_valid(fields, mode):
    """Accept only fields that the stock normalizer would leave unchanged."""
    if layout_frame_width(mode) is None:
        return False
    return normalize_columns(fields, mode) == fields


def preview_rows(settings):
    rows = [{"field": field, "label": label, "ucp_label": label, "ucp_site": site,
             "type": "select", "value": str(settings[field]), "editable": True,
             "fixture_testable": True, "options": [{"value": "0", "label": "Off"},
                                                    {"value": "1", "label": "On"}]}
            for field, (label, site) in LAYOUT_PREVIEW.items()]
    rows.append({"field": LAYOUT_INPUT_ASPECT, "label": "Show Input Aspect",
                 "ucp_label": "Show Input Aspect", "ucp_site": "0x1006b5bbc",
                 "type": "select", "value": settings[LAYOUT_INPUT_ASPECT], "editable": True,
                 "fixture_testable": True, "options": [{"value": "hd", "label": "HD"},
                                                        {"value": "sd", "label": "SD"}]})
    return rows


def layout_preview(payload, settings, mode=None, capacity=None):
    """Illustrative local SVG. Border widths and source aspect are not simulated."""
    windows = decode_geometry(payload)
    if mode is None:
        width = max(w["x"] + w["width"] for w in windows)
        height = max(w["y"] + w["height"] for w in windows)
    else:
        from .layout_catalog import MODES
        width, height = map(int, MODES[mode].split("x"))
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">',
             f'<rect width="{width}" height="{height}" fill="#181818"/>']
    for index, window in enumerate(windows, 1):
        x, y, w, h = (window[k] for k in ("x", "y", "width", "height"))
        if settings["layout-show-border"]:
            parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" '
                         'fill="none" stroke="#55ccff" stroke-width="3"/>')
        if settings["layout-show-aspect"]:
            divisor = gcd(w, h)
            parts.append(f'<text x="{x + w // 2}" y="{y + h // 2}" text-anchor="middle" '
                         f'fill="white" font-size="24">{index} · {w // divisor}:{h // divisor}</text>')
    result = {"settings": settings.copy(), "windows": windows, "svg": "".join(parts) + "</svg>"}
    if capacity is not None and LAYOUT_INPUT_ASPECT in settings:
        result["overlay_overlap_flags"] = overlay_overlap_flags(payload, capacity)
        key = "hd-in-aspect" if settings[LAYOUT_INPUT_ASPECT] == "hd" else "sd-in-aspect"
        _, stored, _, options = LAYOUT_ASPECTS[key]
        result["input_aspect_selection"] = [
            options[fields[stored]] if fields[stored] < len(options) else "unknown"
            for fields in decode_layout_fields(payload, capacity)]
    return result


def layout_rows(serial, payload, mode=None):
    """Expose decoded pixel edges of a local VFA layout, never a device bank."""
    prefix = serial[:3]
    if prefix not in fleet.VFA:
        raise ValueError("layout fixture requires a supported multiviewer")
    windows = decode_geometry(payload)
    if len(windows) > fleet.VFA[prefix][0]:
        raise ValueError("layout exceeds model window capacity")
    rows = []
    for index, window in enumerate(windows, 1):
        values = (window["x"], window["x"] + window["width"] - 1,
                  window["y"], window["y"] + window["height"] - 1)
        for edge, value in zip(LAYOUT_EDGES, values):
            rows.append({"field": f"layout-window-{index}-{edge}",
                         "label": f"Layout window {index} · {edge} (pixels)",
                         "ucp_label": None, "ucp_site": None, "type": "text",
                         "value": str(value), "editable": True, "fixture_testable": True,
                         "options": []})
    column_fields = decode_layout_fields(payload, fleet.VFA[prefix][0])
    for index, (window, fields) in enumerate(zip(windows, column_fields, strict=True), 1):
        values = {"x": window["x"], "y": window["y"], "width": window["width"],
                  "height": window["height"], "border-x": fields["window-14"],
                  "border-y": fields["window-18"]}
        for key, (label, site) in LAYOUT_GEOMETRY.items():
            rows.append({"field": f"layout-window-{index}-{key}",
                         "label": f"Layout window {index} · {label}",
                         "ucp_label": None, "ucp_site": site, "type": "text",
                         "value": str(values[key]), "editable": True,
                         "fixture_testable": True, "options": []})
    capacity = fleet.VFA[prefix][0]
    for index, flags in enumerate(overlay_overlap_flags(payload, capacity), 1):
        for overlay, flag in enumerate(flags, 1):
            rows.append({"field": f"layout-window-{index}-overlay-{overlay}-overlap",
                         "label": f"Layout window {index} · Overlay {overlay} overlap",
                         "ucp_label": None, "ucp_site": "0x1006b1844", "type": "text",
                         "value": "overlap" if flag else "clear", "editable": False,
                         "fixture_testable": False, "options": []})
    column_fields = decode_layout_fields(payload, capacity)
    valid_columns = all(columns_valid(fields, mode) for fields in column_fields)
    for index, fields in enumerate(column_fields, 1):
        # Retain raw read-only aliases for existing Companion feedback IDs.
        for suffix, site in LAYOUT_UNLABELED.items():
            options = LAYOUT_UNLABELED_OPTIONS.get(suffix, ())
            rows.append({"field": f"layout-window-{index}-unlabeled-{suffix}",
                         "label": f"Layout window {index} · Stored field (0x{suffix})",
                         "ucp_label": None, "ucp_site": site,
                         "type": "select" if options else "text",
                         "value": str(fields[f"window-{suffix}"]),
                         "editable": False, "fixture_testable": False,
                         "options": [{"value": str(i), "label": label}
                                     for i, label in enumerate(options)]})
        for key, (stored, site, section, axis) in LAYOUT_OVERLAY_POSITIONS.items():
            rows.append({"field": f"layout-window-{index}-{key}",
                         "label": f"Layout window {index} · {section} {axis}",
                         "ucp_label": None, "ucp_site": site, "type": "text",
                         "value": str(fields[stored]),
                         "editable": mode is not None and overlay_positions_valid(fields, mode),
                         "fixture_testable": mode is not None and overlay_positions_valid(fields, mode),
                         "options": []})
        for key, (stored, site, section) in LAYOUT_SIZE.items():
            code = fields[stored]
            rows.append({"field": f"layout-window-{index}-{key}",
                         "label": f"Layout window {index} · {section} Size",
                         "ucp_label": "Size", "ucp_site": site, "type": "select",
                         "value": str(code) if code < len(LAYOUT_SIZE_OPTIONS) else "unknown",
                         "editable": code < len(LAYOUT_SIZE_OPTIONS),
                         "fixture_testable": code < len(LAYOUT_SIZE_OPTIONS),
                         "options": [{"value": str(i), "label": label}
                                     for i, label in enumerate(LAYOUT_SIZE_OPTIONS)]})
        for key, (label, stored, site, options) in LAYOUT_ASPECTS.items():
            code = fields[stored]
            rows.append({"field": f"layout-window-{index}-{key}",
                         "label": f"Layout window {index} · {label}", "ucp_label": label,
                         "ucp_site": site, "type": "select",
                         "value": str(code) if code < len(options) else "unknown",
                         "editable": code < len(options), "fixture_testable": code < len(options),
                         "options": [{"value": str(i), "label": option} for i, option in enumerate(options)]})
        for key, (stored, site, kind) in LAYOUT_METER_FIELDS.items():
            code = fields[stored]
            rows.append({"field": f"layout-window-{index}-{key}",
                         "label": f"Layout window {index} · Meters " +
                                  ("Y" if key == "meter-y" else "Vertical span"),
                         "ucp_label": None, "ucp_site": site, "type": kind,
                         "value": str(code), "editable": valid_columns,
                         "fixture_testable": valid_columns,
                         "options": ([{"value": str(i), "label": label}
                                      for i, label in enumerate(LAYOUT_METER_SPANS)]
                                     if kind == "select" else [])})
        for key, (label, stored, site, add) in LAYOUT_COLUMNS.items():
            editable = valid_columns
            rows.append({"field": f"layout-window-{index}-{key}",
                         "label": f"Layout window {index} · {label}", "ucp_label": label,
                         "ucp_site": site, "type": "text", "value": str(fields[stored] + add),
                         "editable": editable, "fixture_testable": editable, "options": []})
    # Keep stored codes available for inspection. UCP refresh adds one to
    # the six-bit size code before setting the Tallies size control.
    if fleet.tally_targets(prefix)[0]:
        for index, fields in enumerate(decode_tally_fields(payload, fleet.VFA[prefix][0]), 1):
            rows.append({"field": f"layout-window-{index}-tally-size",
                         "label": f"Layout window {index} · tally size",
                         "ucp_label": None, "ucp_site": "0x1006b542c", "type": "text",
                         "value": str(fields["tally-size-code"] + 1), "editable": True,
                         "fixture_testable": True, "options": []})
            for axis in ("x", "y"):
                code = fields[f"tally-{axis}-offset"]
                rows.append({"field": f"layout-window-{index}-tally-{axis}",
                             "label": f"Layout window {index} · Tallies · {axis.upper()}",
                             "ucp_label": axis.upper(),
                             "ucp_site": "0x1006b5344" if axis == "x" else "0x1006b53b8",
                             "type": "text", "value": str(code), "editable": True,
                             "fixture_testable": True, "options": []})
            for name, value in fields.items():
                code_name = name if name.endswith("-code") else name + "-code"
                rows.append({"field": f"layout-window-{index}-{code_name}",
                             "label": f"Layout window {index} · {name} (stored code)",
                             "ucp_label": None, "ucp_site": None, "type": "text",
                             "value": str(value), "editable": True, "fixture_testable": True,
                             "options": []})
    return rows


def change_layout(serial, payload, field, value, mode=None):
    """Edit a serialized edge and prove that the inverse restores every byte."""
    rows = layout_rows(serial, payload, mode)
    row = next((item for item in rows if item["field"] == field), None)
    if not row or not row["editable"] or not re.fullmatch(r"0|[1-9][0-9]{0,3}", value):
        raise ValueError("unknown layout edge or invalid pixel coordinate")
    coordinate = int(value)
    limit = 2048 if field.rsplit("-", 1)[-1] in ("width", "height") else 2047
    if coordinate > limit:
        raise ValueError("layout coordinate exceeds 11-bit bounds")
    index = int(field.split("-")[2]) - 1
    capacity = fleet.VFA[serial[:3]][0]
    geometry_key = field.split("-", 3)[3]
    if geometry_key in LAYOUT_GEOMETRY:
        original_value = int(row["value"])
        if geometry_key.startswith("border-"):
            stored = "window-14" if geometry_key == "border-x" else "window-18"
            changed = encode_layout_fields(payload, capacity, {index: {stored: coordinate}})
            observed = decode_layout_fields(changed, capacity)[index][stored]
            restored = encode_layout_fields(changed, capacity, {index: {stored: original_value}})
        else:
            def replace_geometry(source, number):
                windows = decode_geometry(source)
                key = {"x": "x", "y": "y", "width": "width", "height": "height"}[geometry_key]
                windows[index][key] = number
                return encode_geometry(source, windows)

            changed = replace_geometry(payload, coordinate)
            observed = next(int(item["value"]) for item in layout_rows(serial, changed, mode)
                            if item["field"] == field)
            restored = replace_geometry(changed, original_value)
        if observed != coordinate or restored != payload:
            raise ValueError("layout geometry readback or exact restore failed")
        return changed
    position = LAYOUT_OVERLAY_POSITIONS.get(field.split("-", 3)[3])
    if position:
        stored, _, _, _ = position
        if coordinate > 2047 or mode is None:
            raise ValueError("overlay position requires a frame mode and an 11-bit value")
        changed = encode_layout_fields(payload, capacity, {index: {stored: coordinate}})
        fields = decode_layout_fields(changed, capacity)[index]
        if not overlay_positions_valid(fields, mode):
            raise ValueError("overlay position would require native clamping")
        restored = encode_layout_fields(changed, capacity, {index: {stored: int(row["value"])}})
        if fields[stored] != coordinate or restored != payload:
            raise ValueError("overlay position readback or exact restore failed")
        return changed
    size = LAYOUT_SIZE.get(field.split("-", 3)[3])
    if size:
        stored, _, _ = size
        if not row["editable"] or value not in map(str, range(len(LAYOUT_SIZE_OPTIONS))):
            raise ValueError("unknown or unavailable layout size code")
        changed = encode_layout_fields(payload, capacity, {index: {stored: coordinate}})
        fields = decode_layout_fields(changed, capacity)[index]
        if mode is not None and not overlay_positions_valid(fields, mode):
            raise ValueError("overlay size would require native clamping")
        observed = fields[stored]
        restored = encode_layout_fields(changed, capacity, {index: {stored: int(row["value"])}})
        if observed != coordinate or restored != payload:
            raise ValueError("layout size readback or exact restore failed")
        return changed
    aspect = LAYOUT_ASPECTS.get(field.split("-", 3)[3])
    if aspect:
        _, stored, _, options = aspect
        if not row["editable"] or value not in map(str, range(len(options))):
            raise ValueError("unknown or unavailable layout aspect code")
        changed = encode_layout_fields(payload, capacity, {index: {stored: int(value)}})
        observed = decode_layout_fields(changed, capacity)[index][stored]
        restored = encode_layout_fields(changed, capacity, {index: {stored: int(row["value"])}})
        if observed != int(value) or restored != payload:
            raise ValueError("layout aspect readback or exact restore failed")
        return changed
    meter = LAYOUT_METER_FIELDS.get(field.split("-", 3)[3])
    if meter:
        stored, _, kind = meter
        if not row["editable"] or (kind == "select" and coordinate >= len(LAYOUT_METER_SPANS)):
            raise ValueError("meter position or span is unavailable")
        changed = encode_layout_fields(payload, capacity, {index: {stored: coordinate}})
        records = decode_layout_fields(changed, capacity)
        if not all(columns_valid(fields, mode) for fields in records):
            raise ValueError("meter position or span would require native clamping")
        restored = encode_layout_fields(changed, capacity, {index: {stored: int(row["value"])}})
        if records[index][stored] != coordinate or restored != payload:
            raise ValueError("meter position or span readback or exact restore failed")
        return changed
    column = LAYOUT_COLUMNS.get(field.split("-", 3)[3])
    if column:
        _, stored, _, add = column
        if not row["editable"] or not add <= coordinate <= (32 if add else 2047):
            raise ValueError("layout column is unavailable or outside its range")
        changed = encode_layout_fields(payload, capacity, {index: {stored: coordinate - add}})
        observed = decode_layout_fields(changed, capacity)[index]
        if not all(columns_valid(fields, mode) for fields in decode_layout_fields(changed, capacity)):
            raise ValueError("layout column would require native position clamping")
        restored = encode_layout_fields(changed, capacity, {index: {stored: int(row["value"]) - add}})
        if observed[stored] != coordinate - add or restored != payload:
            raise ValueError("layout readback or exact restore failed")
        return changed
    if field.endswith(("-tally-x", "-tally-y")):
        if coordinate > 2047:
            raise ValueError("displayed tally coordinate must fit 11 bits")
        axis = field[-1]
        name = f"tally-{axis}-offset"
        changed = encode_tally_fields(payload, capacity, {index: {name: coordinate}})
        observed = decode_tally_fields(changed, capacity)[index][name]
        restored = encode_tally_fields(changed, capacity, {index: {name: int(row["value"])}})
        if observed != coordinate or restored != payload:
            raise ValueError("tally coordinate readback or exact restore failed")
        return changed
    if field.endswith("-tally-size"):
        if not 1 <= coordinate <= 64:
            raise ValueError("displayed tally size must be between 1 and 64")
        changed = encode_tally_fields(payload, capacity, {index: {"tally-size-code": coordinate - 1}})
        if (decode_tally_fields(changed, capacity)[index]["tally-size-code"] != coordinate - 1
                or encode_tally_fields(changed, capacity, {index: {
                    "tally-size-code": int(row["value"]) - 1}}) != payload):
            raise ValueError("layout readback or exact restore failed")
        return changed
    if field.endswith("-code"):
        name = field.split("-", 3)[3]
        if name != "tally-size-code":
            name = name.removesuffix("-code")
        _, width = tally_fields(capacity)[name]
        if coordinate >= 1 << width:
            raise ValueError("stored tally code exceeds field width")
        changed = encode_tally_fields(payload, capacity, {index: {name: coordinate}})
        observed = decode_tally_fields(changed, capacity)[index][name]
        restored = encode_tally_fields(changed, capacity, {index: {name: int(row["value"])}})
        if observed != coordinate or restored != payload:
            raise ValueError("layout readback or exact restore failed")
        return changed

    def replace(source, pixel):
        windows = decode_geometry(source)
        window = windows[index]
        left, top = window["x"], window["y"]
        right = left + window["width"] - 1
        bottom = top + window["height"] - 1
        edge = field.split("-", 3)[3]
        if edge == "left":
            left = pixel
        elif edge == "right-inclusive":
            right = pixel
        elif edge == "top":
            top = pixel
        else:
            bottom = pixel
        if left > right or top > bottom:
            raise ValueError("layout edges would invert the window")
        window.update(x=left, y=top, width=right-left+1, height=bottom-top+1)
        return encode_geometry(source, windows)

    changed = replace(payload, coordinate)
    observed = next(item["value"] for item in layout_rows(serial, changed) if item["field"] == field)
    if observed != value or replace(changed, int(row["value"])) != payload:
        raise ValueError("layout readback or exact restore failed")
    return changed


@lru_cache(maxsize=1)
def display_catalog():
    """Read the packaged static label and menu evidence catalog."""
    return json.loads(Path(__file__).with_name("ucp_catalog.json").read_text())["models"]


def choices_for(prefix, name):
    if name == "auto-save":
        return []  # Persistence changes remain disabled.
    if prefix in fleet.VFA and re.fullmatch(r"status-format-\d+", name):
        return []
    bulk = re.fullmatch(r"meter-pairs-(left|right)-all", name)
    if bulk and prefix in fleet.VFA_AUDIO_METERS:
        maximum = fleet.meter_pair_field(prefix, 0, bulk[1])[2]
        return list(map(str, range(maximum + 1)))
    if prefix in fleet.VFA_AUDIO_METERS and re.fullmatch(r"window-\d+-meter-(left|right)-raw", name):
        return []
    if prefix in fleet.VFA and re.fullmatch(r"status-format-\d+-bytes", name):
        return []
    # OBA's one-bit selector aliases two visible menu entries. Expose its
    # decoded state as feedback while keeping the ambiguous action disabled.
    if name == "tally-target" and prefix == "OBA":
        return []
    if name in KPA_STATUS_FIELDS and (prefix in ("KPA", "KPB") or
                                     prefix in fleet.CPA_STATUS | fleet.KPA_LEGACY):
        return []
    fields = fleet.fields_for(prefix)
    if name in fields and prefix in fields[name][0]:
        return list(fields[name][3])
    if name == "tally-target" and prefix in fleet.TALLY_FIELDS:
        return list(fleet.TALLY_FIELDS[prefix][2])
    if prefix in fleet.VFA:
        if name == "graticule-all-preset":
            return list(fleet.VFA_GRATICULE_PRESETS)
        if name == "output":
            return ["multiview", *map(str, range(1, fleet.VFA[prefix][0]+1))]
        if name == "multiview":
            return ["on", "off"]
        if name == "multiview-format":
            return [label for _, label in fleet.multiview_formats(prefix)]
        if name == "umd-all" or name.startswith(("graticule-all-", "flip-all-")):
            return ["off", "on"]
        match = re.fullmatch(r"window-\d+-(.+)", name)
        if match:
            field = match[1]
            if field == "text":
                return []
            if field == "graticule-preset":
                return list(fleet.VFA_GRATICULE_PRESETS)
            if field in fleet.GRATICULE_GEOMETRY:
                return list(fleet.HALF_PERCENT)
            if field.startswith("graticule-") or field.startswith("flip-") or field == "umd":
                return ["off", "on"]
            if field == "source":
                return list(map(str, range(1, fleet.VFA[prefix][0]+1)))
            if field == "tsl":
                return list(map(str, range(128)))
            if field in ("meter-left", "meter-right") and prefix in fleet.VFA_AUDIO_METERS:
                _, _, maximum = fleet.meter_pair_field(prefix, int(name.split("-")[1])-1, field[6:])
                return list(map(str, range(maximum+1)))
    if name == "motion-detect" and prefix in fleet.SCALERS - {"LXA", "LXB"}:
        return list(map(str, range(1024)))
    if name == "overlay-text" and prefix in fleet.CONVERTER_GRATICULES:
        return []
    if name == "graticule-preset" and prefix in fleet.CONVERTER_GRATICULES:
        return list(fleet.CONVERTER_GRATICULE_PRESETS)
    return None


def control_rows(prefix, raw):
    rows = []
    catalog = display_catalog().get(prefix, {})
    for name, value in fleet.decode_controls(prefix, raw).items():
        choices = choices_for(prefix, name)
        if choices is None:
            continue
        if name == "graticule-all-preset":
            rows.append({"field": name, "label": "Graticules · All presets",
                         "ucp_label": None, "ucp_site": None, "type": "select",
                         "value": value, "editable": value in choices,
                         "options": [{"value": item, "label": fleet.VFA_GRATICULE_ALL_LABELS[item]}
                                     for item in choices]})
            continue
        if prefix in fleet.VFA and re.fullmatch(r"status-format-\d+", name):
            index = int(name.split("-")[2])
            rows.append({"field": name, "label": f"Input {index} · Status",
                         "ucp_label": None, "ucp_site": "0x1006b27ec",
                         "type": "text", "value": value, "editable": False, "options": []})
            continue
        if prefix in fleet.VFA and re.fullmatch(r"status-format-\d+-bytes", name):
            index = int(name.split("-")[2])
            rows.append({"field": name, "label": f"Status · Format {index} raw bytes",
                         "ucp_label": None, "ucp_site": "0x1006b27ec",
                         "type": "text", "value": value, "editable": False,
                         "options": []})
            continue
        meter_raw = re.fullmatch(r"window-(\d+)-meter-(left|right)-raw", name)
        if meter_raw:
            index, side = meter_raw.groups()
            rows.append({"field": name, "label": f"Window {index} · Pairs on {side.title()} (raw code)",
                         "ucp_label": None, "ucp_site": None, "type": "text", "value": value,
                         "editable": False, "options": []})
            continue
        ambiguous_tally = name == "tally-target" and prefix == "OBA"
        text = name.endswith("-text") or name == "overlay-text" or name in KPA_STATUS_FIELDS or ambiguous_tally
        editable = value is not None and name != "auto-save" and name not in KPA_STATUS_FIELDS and not ambiguous_tally
        if choices and value not in choices:
            editable = False
        entry = catalog.get(name, {})
        label = entry.get("label")
        display = (entry.get("display_label") or
                   (f"{entry['tab']} · {label}" if label else name.replace("-", " ").title()))
        if name == "graticule-preset" and prefix in fleet.CONVERTER_GRATICULES:
            entry = {**entry, "options": fleet.CONVERTER_GRATICULE_LABELS}
        if name == "layout" and prefix in fleet.VFA:
            entry = {**entry, "options": {str(i+1): f"{i+1} - {label}"
                                          for i, label in enumerate(SLOTS)}}
        rows.append({"field": name, "label": display, "ucp_label": label,
                     "ucp_site": entry.get("site"),
                     "type": "text" if text else "select",
                     "value": value, "editable": editable,
                     "options": [{"value": item, "label": entry.get("options", {}).get(item, item)}
                                 for item in choices]})
    labels, _ = fleet.tally_targets(prefix) if prefix in fleet.VFA else ((), 0)
    if labels:
        # This is the stock refresh projection if the control is visible and idle.
        # It is deliberately separate from the fixture's full register decoding.
        index = raw[0x57] & 1
        rows.append({"field": "tally-target-stock-selection",
                     "label": "Tally target · Stock refresh projection",
                     "ucp_label": None, "ucp_site": "0x1006bd174",
                     "type": "text", "value": labels[index], "editable": False, "options": []})
        rows.append({"field": "tally-target-raw", "label": "Tally target · Raw byte",
                     "ucp_label": None, "ucp_site": "0x1006bd174",
                     "type": "text", "value": f"0x{raw[0x57]:02x}",
                     "editable": False, "options": []})
    if entry := catalog.get("firmware-version"):
        rows.append({"field": "firmware-version", "label": f"Status · {entry['label']}",
                     "ucp_label": entry["label"], "ucp_site": entry["site"],
                     "type": "text", "value": fleet.ucp_register_version(raw),
                     "editable": False, "options": []})
    return rows


def testable_controls(serial, raw):
    """Probe reversible changes on independent copies of a register image only."""
    FixtureBackend(serial, raw)
    results = []
    baselines = custom_graticule_baselines(serial[:3], raw)
    for row in control_rows(serial[:3], raw):
        result = {"field": row["field"], "label": row["label"],
                  "baseline": row["value"], "fixture_testable": False}
        if row["field"] in baselines:
            baseline = baselines[row["field"]]
            changed = replace_fixture_geometry(serial[:3], raw, row["field"], "letterbox", baseline)
            restored = replace_fixture_geometry(serial[:3], changed, row["field"], "local-baseline", baseline)
            if restored != bytes(raw):
                raise ValueError("custom graticule restore differs from baseline")
            result.update(fixture_testable=True, probe_value="letterbox", restore="saved local geometry")
        elif not row["editable"]:
            result["reason"] = "baseline or control is not safely editable"
        else:
            choices = [option["value"] for option in row["options"]]
            if row["type"] == "text":
                choices = ["UCP TEST" if row["value"] != "UCP TEST" else "UCP ALT"]
            alternatives = [choice for choice in choices if choice != row["value"]]
            if not alternatives:
                result["reason"] = "no alternate mapped value"
            else:
                # Try both ends for large numeric menus. A geometry constraint
                # can reject the first value while permitting the last.
                probes = alternatives if len(alternatives) <= 64 else [alternatives[0], alternatives[-1]]
                for value in probes:
                    backend = FixtureBackend(serial, raw)
                    try:
                        fleet.set_control(serial, row["field"], value, backend=backend)
                        if fleet.decode_controls(serial[:3], backend.raw).get(row["field"]) != value:
                            raise ValueError("change readback mismatch")
                        fleet.set_control(serial, row["field"], row["value"], backend=backend)
                        if bytes(backend.raw) != bytes(raw):
                            raise ValueError("restore differs from baseline")
                        result.pop("reason", None)
                        result.update(fixture_testable=True, probe_value=value)
                        break
                    except (ValueError, RuntimeError, KeyError) as exc:
                        result["reason"] = str(exc)
        results.append(result)
    return results


def identity_rows(eeprom):
    """Decode the 16-byte name used by the pinned decimctl reader."""
    if len(eeprom) != 128:
        raise ValueError("expected a 128-byte EEPROM snapshot")
    name = bytes(eeprom[92:108]).split(b"\0", 1)[0].decode("ascii", errors="replace")
    return [{"field": "custom-name", "label": "Status · Custom Name",
             "ucp_label": "Custom Name", "type": "text", "value": name,
             "editable": False, "fixture_testable": False, "options": []}]


def graticule_ranges(prefix, field):
    """Return only the geometry bytes belonging to a supported preset."""
    if field == "graticule-preset" and prefix in fleet.CONVERTER_GRATICULES:
        return ((0x51, 4), (0x56, 4))
    match = re.fullmatch(r"window-([1-9]|1[0-6])-graticule-preset", field)
    if match and prefix in fleet.VFA and int(match[1]) <= fleet.VFA[prefix][0]:
        return ((0x80 + 8 * (int(match[1]) - 1), 8),)
    return ()


def custom_graticule_baselines(prefix, raw):
    """Save valid custom geometry for local fixture restoration only."""
    names = (["graticule-preset"] if prefix in fleet.CONVERTER_GRATICULES else
             [f"window-{i+1}-graticule-preset" for i in range(fleet.VFA[prefix][0])]
             if prefix in fleet.VFA else [])
    decoded = fleet.decode_controls(prefix, raw)
    saved = {}
    for name in names:
        if decoded.get(name) != "custom":
            continue
        ranges = graticule_ranges(prefix, name)
        geometry = b"".join(raw[start:start+size] for start, size in ranges)
        rectangles = [geometry[i:i+4] for i in (0, 4)]
        if len(geometry) == 8 and all(
                max(rect) <= 200 and rect[0] + 20 <= rect[2] and rect[1] + 20 <= rect[3]
                for rect in rectangles):
            saved[name] = geometry
    return saved


def geometry_bytes(raw, ranges):
    return b"".join(raw[start:start+size] for start, size in ranges)


def replace_fixture_geometry(prefix, raw, field, value, baseline):
    """Change an in-memory image using only a preset or its saved local baseline."""
    ranges = graticule_ranges(prefix, field)
    if not ranges or len(baseline) != 8:
        raise ValueError("unsupported local graticule")
    if value == "local-baseline":
        data = baseline
    elif prefix in fleet.VFA and value in fleet.VFA_GRATICULE_PRESETS:
        data = fleet.VFA_GRATICULE_PRESETS[value]
    elif prefix in fleet.CONVERTER_GRATICULES and value in fleet.CONVERTER_GRATICULE_PRESETS:
        first, second = fleet.CONVERTER_GRATICULE_PRESETS[value]
        data = bytes(first + second)
    else:
        raise ValueError("unsupported local graticule value")
    changed = bytearray(raw)
    pos = 0
    for start, size in ranges:
        changed[start:start+size] = data[pos:pos+size]
        pos += size
    return bytes(changed)


class FixtureSession:
    def __init__(self, images, layouts=None, catalogs=None, identities=None):
        self.images = {}
        self.identities = {}
        self.rows = {}
        self.preset_baselines = {}
        self.layouts = {}
        self.catalogs = {}
        self.previews = {}
        self.converter_previews = {}
        self.converter_auto = {}
        self.lock = threading.Lock()
        for serial, raw in images.items():
            FixtureBackend(serial, raw)  # Validate identity and image shape.
            self.images[serial] = bytes(raw)
            if serial[:3] in fleet.KPA_FAMILY:
                # Local starting selections are illustrative. Stock startup is unknown.
                self.converter_previews[serial] = dict.fromkeys(converter_preview_controls(), "0")
                self.converter_auto[serial] = False
            self.preset_baselines[serial] = custom_graticule_baselines(serial[:3], raw)
            self.rows[serial] = self.advertised_rows(serial, raw, self.preset_baselines[serial])
        for serial, eeprom in (identities or {}).items():
            if serial not in self.images:
                raise ValueError("identity requires a matching register fixture")
            self.identities[serial] = identity_rows(eeprom)
        for serial, payload in (layouts or {}).items():
            if serial not in self.images:
                raise ValueError("layout requires a matching register fixture")
            layout_rows(serial, payload)
            self.layouts[serial] = bytes(payload)
        for serial, catalog in (catalogs or {}).items():
            if serial not in self.images or serial in self.layouts or catalog.prefix != serial[:3]:
                raise ValueError("layout catalog requires a matching register fixture and no standalone layout")
            layout_rows(serial, catalog.payload)
            self.catalogs[serial] = catalog
            self.layouts[serial] = catalog.payload
        # These are local preview preferences. Stock startup values are unknown.
        self.previews = {serial: {**dict.fromkeys(LAYOUT_PREVIEW, 0), LAYOUT_INPUT_ASPECT: "hd"}
                         for serial in self.layouts}

    @staticmethod
    def advertised_rows(serial, raw, preset_baselines=None):
        rows = control_rows(serial[:3], raw)
        probes = {item["field"]: item for item in testable_controls(serial, raw)}
        for row in rows:
            probe = probes[row["field"]]
            row["fixture_testable"] = probe["fixture_testable"]
            row["editable"] = row["editable"] and probe["fixture_testable"]
            baseline = (preset_baselines or {}).get(row["field"])
            if baseline is not None:
                ranges = graticule_ranges(serial[:3], row["field"])
                current = geometry_bytes(raw, ranges)
                presets = (fleet.VFA_GRATICULE_PRESETS if serial[:3] in fleet.VFA else
                           {k: bytes(a + b) for k, (a, b) in fleet.CONVERTER_GRATICULE_PRESETS.items()})
                known = next((key for key, data in presets.items() if data == current), None)
                if current == baseline or known is not None:
                    row["value"] = "local-baseline" if current == baseline else known
                    row["options"] = [*row["options"], {"value": "local-baseline", "label": "Restore initial local geometry"}]
                    row["editable"] = row["fixture_testable"] = True
                    row["local_baseline_restore"] = True
        return rows

    def status(self):
        with self.lock:
            return {"source": "ucp-offline-fixture", "devices": [
                {"serial": serial, "model": fleet.MODELS[serial[:3]], "online": True,
                 "observed_at": datetime.now(timezone.utc).isoformat(),
                 "configuration": {"ucp_fixture": True,
                                   "raw_registers_hex": raw.hex(),
                                   **({"converter_preview": converter_preview_state(self.converter_previews[serial], serial[:3], raw)}
                                      if serial in self.converter_previews else {}),
                                   **({"layout_preview": layout_preview(self.layouts[serial], self.previews[serial],
                                        self.catalogs[serial].selected[0] if serial in self.catalogs else None,
                                        fleet.VFA[serial[:3]][0])}
                                      if serial in self.previews else {}),
                                   "ucp_controls": self.rows[serial] + self.identities.get(serial, []) +
                                   (converter_preview_rows(self.converter_previews[serial], serial[:3], raw,
                                                           self.converter_auto[serial])
                                    if serial in self.converter_previews else []) +
                                   (preview_rows(self.previews[serial]) if serial in self.previews else []) +
                                   (self.catalogs[serial].rows() if serial in self.catalogs else []) +
                                   (layout_rows(serial, self.layouts[serial],
                                      self.catalogs[serial].selected[0] if serial in self.catalogs else None)
                                    if serial in self.layouts else [])}}
                for serial, raw in self.images.items()]}

    def refresh_converter_preview(self, serial, raw):
        if not self.converter_auto.get(serial):
            return
        input_index, output_index_value, _ = synchronized_indices(serial[:3], raw)
        settings = self.converter_previews[serial]
        for field, index in zip(settings, (input_index, output_index_value)):
            choices = converter_preview_controls(serial[:3])[field]["items"]
            if 0 <= index < len(choices):
                settings[field] = str(index)

    def change(self, serial, field, value):
        with self.lock:
            if serial not in self.images or not isinstance(field, str) or not isinstance(value, str):
                raise ValueError("unknown fixture or invalid control")
            if serial in self.converter_previews and field in converter_preview_controls():
                choices = converter_preview_controls(serial[:3])[field]["items"]
                if value not in {item["value"] for item in choices}:
                    raise ValueError("invalid converter preview selection")
                self.converter_previews[serial][field] = value
                return {"field": field, "value": value, "source": "ucp-offline-fixture"}
            if serial in self.converter_previews and field == "aspect-preview":
                if value not in ("0", "1"):
                    raise ValueError("invalid automatic preview selection")
                self.converter_auto[serial] = value == "1"
                self.refresh_converter_preview(serial, self.images[serial])
                return {"field": field, "value": value, "source": "ucp-offline-fixture"}
            if serial in self.previews and field in LAYOUT_PREVIEW:
                if value not in ("0", "1"):
                    raise ValueError("invalid preview setting")
                self.previews[serial][field] = int(value)
                return {"field": field, "value": value, "source": "ucp-offline-fixture"}
            if serial in self.previews and field == LAYOUT_INPUT_ASPECT:
                if value not in ("hd", "sd"):
                    raise ValueError("invalid input aspect preview selection")
                self.previews[serial][field] = value
                return {"field": field, "value": value, "source": "ucp-offline-fixture"}
            if field in SELECTORS and serial in self.catalogs:
                catalog = self.catalogs[serial]
                catalog.select(field, value)
                self.layouts[serial] = catalog.payload
                return {"field": field, "value": value, "source": "ucp-offline-fixture"}
            if field.startswith("layout-window-") and serial in self.layouts:
                mode = self.catalogs[serial].selected[0] if serial in self.catalogs else None
                self.layouts[serial] = change_layout(serial, self.layouts[serial], field, value, mode)
                if serial in self.catalogs:
                    self.catalogs[serial].store(self.layouts[serial])
                return {"field": field, "value": value, "source": "ucp-offline-fixture"}
            raw = self.images[serial]
            row = next((r for r in self.rows[serial] if r["field"] == field), None)
            if not row or not row["editable"]:
                raise ValueError("control is unavailable or its baseline cannot be restored")
            baseline = self.preset_baselines[serial].get(field)
            if baseline is not None and row.get("local_baseline_restore"):
                changed = replace_fixture_geometry(serial[:3], raw, field, value, baseline)
                previous = row["value"]
                restored = replace_fixture_geometry(serial[:3], changed, field, previous, baseline)
                if restored != raw:
                    raise ValueError("requested value cannot restore the exact fixture baseline")
                rows = self.advertised_rows(serial, changed, self.preset_baselines[serial])
                self.images[serial] = changed
                self.rows[serial] = rows
                self.refresh_converter_preview(serial, changed)
                return {"field": field, "value": value, "source": "ucp-offline-fixture"}
            backend = FixtureBackend(serial, raw)
            fleet.set_control(serial, field, value, backend=backend)
            observed = fleet.decode_controls(serial[:3], backend.raw).get(field)
            if observed != value:
                raise ValueError("fixture readback mismatch")
            restore = FixtureBackend(serial, backend.raw)
            fleet.set_control(serial, field, row["value"], backend=restore)
            if bytes(restore.raw) != raw:
                raise ValueError("requested value cannot restore the exact fixture baseline")
            rows = self.advertised_rows(serial, backend.raw, self.preset_baselines[serial])
            self.images[serial] = bytes(backend.raw)
            self.rows[serial] = rows
            self.refresh_converter_preview(serial, backend.raw)
            return {"field": field, "value": observed, "source": "ucp-offline-fixture"}


def handler_for(session):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, data):
            body = json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            match = re.fullmatch(r"/api/ucp/fixture/preview/([A-Za-z0-9_-]+)\.svg", self.path)
            if match:
                serial = match[1]
                with session.lock:
                    if serial not in session.converter_previews:
                        return self.reply(404, {"error": "preview not found"})
                    svg = converter_preview_state(session.converter_previews[serial], serial[:3],
                                                  session.images[serial])["svg"].encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
                self.send_header("Content-Length", str(len(svg)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(svg)
                return
            self.reply(200, session.status()) if self.path == "/api/status" else self.reply(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/api/ucp/fixture/control":
                return self.reply(404, {"error": "not found"})
            # Browsers cannot submit cross-origin requests to this local fixture service.
            if self.headers.get("Origin") or self.headers.get_content_type() != "application/json":
                return self.reply(403, {"error": "JSON clients only"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    raise ValueError("invalid request length")
                data = json.loads(self.rfile.read(length))
                result = session.change(data["serial"], data["field"], data["value"])
            except (ValueError, KeyError, TypeError, RuntimeError) as exc:
                return self.reply(400, {"error": str(exc)})
            self.reply(200, result)

    return Handler


def add_fixture_args(parser, *, required=True):
    parser.add_argument("--image", action="append", required=required, default=[], metavar="SERIAL=PATH")
    parser.add_argument("--layout", action="append", default=[], metavar="SERIAL=PATH",
                        help="optional local VFA payload of 128-byte window records")
    parser.add_argument("--layout-catalog", action="append", default=[], metavar="SERIAL=PATH",
                        help="JSON manifest of explicitly supplied local layout payloads")
    parser.add_argument("--identity-eeprom", action="append", default=[], metavar="SERIAL=PATH",
                        help="optional 128-byte local EEPROM snapshot for read-only custom name")


def load_fixture_session(args, parser):
    images = {}
    for item in args.image:
        serial, path = item.split("=", 1)
        if serial in images:
            parser.error("duplicate serial")
        images[serial] = Path(path).read_bytes()
    layouts = {}
    for item in args.layout:
        serial, path = item.split("=", 1)
        if serial in layouts:
            parser.error("duplicate layout")
        layouts[serial] = Path(path).read_bytes()
    catalogs = {}
    for item in args.layout_catalog:
        serial, path = item.split("=", 1)
        if serial in catalogs:
            parser.error("duplicate layout catalog")
        catalogs[serial] = LayoutCatalog.load(serial[:3], path)
    identities = {}
    for item in args.identity_eeprom:
        serial, path = item.split("=", 1)
        if serial in identities:
            parser.error("duplicate identity")
        identities[serial] = Path(path).read_bytes()
    return FixtureSession(images, layouts, catalogs, identities)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_fixture_args(parser)
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port),
                             handler_for(load_fixture_session(args, parser))) as server:
        print(json.dumps({"host": "127.0.0.1", "port": server.server_port}), flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
