"""Offline layout selections backed by explicitly supplied record files."""
import json
from pathlib import Path

from . import fleet
from .layout import decode_geometry, layout_offset

MODES = ("720x480", "720x576", "1280x720", "1920x1080")
SLOTS = ("100% no Border", "100% with Border", "90% no Border", "90% with Border",
         "100% no Border + Gap", "100% with Border + Gap", "90% no Border + Gap",
         "90% with Border + Gap", *("Custom" for _ in range(22)), "Top to Bottom", "Left to Right")
SELECTORS = ("layout-mode", "layout-windows", "layout-slot")


class LayoutCatalog:
    """Keep edits in memory for each explicitly supplied layout."""

    def __init__(self, prefix, entries, selected):
        if prefix not in fleet.VFA:
            raise ValueError("layout catalog requires a supported multiviewer")
        self.prefix = prefix
        self.entries = {}
        for key, payload in entries.items():
            if len(key) != 3 or any(type(n) is not int for n in key):
                raise ValueError("invalid layout key")
            mode, count, slot = key
            layout_offset(mode, count, slot)
            if count > fleet.VFA[prefix][0] or len(decode_geometry(payload)) != count:
                raise ValueError("layout count does not match model or payload")
            self.entries[key] = bytes(payload)
        self.selected = tuple(selected)
        if any(type(n) is not int for n in self.selected) or self.selected not in self.entries:
            raise ValueError("selected layout is absent")

    @classmethod
    def load(cls, prefix, path):
        path = Path(path)
        data = json.loads(path.read_text())
        entries = {}
        for item in data["layouts"]:
            key = tuple(item["key"])
            if key in entries:
                raise ValueError("duplicate layout key")
            entries[key] = (path.parent / item["payload"]).read_bytes()
        return cls(prefix, entries, data["selected"])

    @property
    def payload(self):
        return self.entries[self.selected]

    def rows(self):
        rows = []
        for index, field in enumerate(SELECTORS):
            choices = sorted({key[index] for key in self.entries
                              if all(key[i] == self.selected[i] for i in range(3) if i != index)})
            def label(value):
                if index == 0:
                    return MODES[value]
                if index == 1:
                    return str(value)
                return f"{value+1} - {SLOTS[value]}"
            rows.append({"field": field, "label": ("Layout mode", "Layout windows", "Layout slot")[index],
                         "ucp_label": ("Mode", "Windows", "Layout")[index], "ucp_site": None,
                         "type": "select", "value": str(self.selected[index]),
                         "editable": len(choices) > 1, "fixture_testable": len(choices) > 1,
                         "options": [{"value": str(n), "label": label(n)} for n in choices]})
        return rows

    def select(self, field, value):
        if field not in SELECTORS or not isinstance(value, str) or not value.isdecimal():
            raise ValueError("invalid layout selector")
        index = SELECTORS.index(field)
        key = list(self.selected)
        key[index] = int(value)
        if str(key[index]) != value or tuple(key) not in self.entries:
            raise ValueError("layout selection is not supplied")
        self.selected = tuple(key)

    def store(self, payload):
        if len(decode_geometry(payload)) != self.selected[1]:
            raise ValueError("layout count changed")
        self.entries[self.selected] = bytes(payload)
