"""Window graticule metadata and reversible fixture behavior."""
import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from decimator_net.ucp_fixture import control_rows

ROOT = Path(__file__).resolve().parents[1]


class GraticuleCatalogTests(unittest.TestCase):
    def test_every_window_has_native_preset_labels_and_site(self):
        evidence = json.loads((ROOT / "docs/evidence/ucp306-vfa-graticule-presets.json").read_text())
        labels = list(evidence["constructor"]["sites"].values())
        for prefix, (count, *_) in fleet.VFA.items():
            raw = bytearray(b"GW" + bytes(510))
            for index in range(count):
                raw[0x80+8*index:0x88+8*index] = fleet.VFA_GRATICULE_PRESETS["anamorphic"]
            rows = {row["field"]: row for row in control_rows(prefix, raw)}
            for index in range(count):
                name = f"window-{index+1}-graticule-preset"
                row = rows[name]
                self.assertEqual(row["label"], f"Window {index+1} · Graticule preset")
                self.assertEqual([option["label"] for option in row["options"]], labels)
                self.assertEqual(row["ucp_site"], "0x1006b7ae4")
                self.assertIsNone(row["ucp_label"])  # Contextual group name.
                self.assertTrue(row["editable"])
                backend = FixtureBackend(prefix + "001", raw)
                fleet.set_control(prefix + "001", name, "letterbox", backend=backend)
                expected = bytearray(raw)
                expected[0x80+8*index:0x88+8*index] = fleet.VFA_GRATICULE_PRESETS["letterbox"]
                self.assertEqual(backend.raw, expected)
                self.assertEqual(fleet.decode_controls(prefix, backend.raw)[name], "letterbox")
                fleet.set_control(prefix + "001", name, "anamorphic", backend=backend)
                self.assertEqual(backend.raw, raw)

    def test_custom_geometry_is_visible_and_preset_is_disabled(self):
        raw = b"GW" + bytes(510)
        rows = {row["field"]: row for row in control_rows("MQD", raw)}
        self.assertEqual(rows["window-4-graticule-preset"]["value"], "custom")
        self.assertFalse(rows["window-4-graticule-preset"]["editable"])
        row = rows["window-4-graticule-2-y-end"]
        self.assertEqual(row["ucp_site"], "0x1006b7fac")
        self.assertEqual(row["label"], "Window 4 · Graticule · 2 Y End")
