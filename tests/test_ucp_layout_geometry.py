import unittest

from decimator_net.layout import decode_geometry
from decimator_net.ucp_fixture import change_layout, layout_rows
from tools.ucp_coverage import vfa_instances


class LayoutGeometryTests(unittest.TestCase):
    def setUp(self):
        # Two independent 128-byte records with nonzero neighboring bits.
        record = bytearray([0xa5] * 128)
        packed = 20 | (119 << 11) | (30 << 22) | (229 << 33)
        record[:6] = (packed | (0xa << 44)).to_bytes(6, "little")
        self.raw = bytes(record * 2)

    def test_geometry_controls_preserve_dimensions_and_restore(self):
        for key, value, expected in (
            ("x", "40", dict(x=40, y=30, width=100, height=200)),
            ("y", "50", dict(x=20, y=50, width=100, height=200)),
            ("width", "80", dict(x=20, y=30, width=80, height=200)),
            ("height", "100", dict(x=20, y=30, width=100, height=100)),
        ):
            field = "layout-window-1-" + key
            old = next(r["value"] for r in layout_rows("MQD001", self.raw) if r["field"] == field)
            changed = change_layout("MQD001", self.raw, field, value)
            self.assertEqual(decode_geometry(changed)[0], expected)
            self.assertEqual(changed[6:], self.raw[6:])
            self.assertEqual(changed[5] & 0xf0, self.raw[5] & 0xf0)
            self.assertEqual(change_layout("MQD001", changed, field, old), self.raw)

    def test_border_fields_and_bounds(self):
        for key, offset in (("border-x", 0x1ad), ("border-y", 0x1b8)):
            field = "layout-window-1-" + key
            old = next(r["value"] for r in layout_rows("MQD001", self.raw) if r["field"] == field)
            changed = change_layout("MQD001", self.raw, field, "123")
            mask = 2047 << offset
            before = int.from_bytes(self.raw[:128], "little")
            after = int.from_bytes(changed[:128], "little")
            self.assertEqual(after & ~mask, before & ~mask)
            self.assertEqual((after >> offset) & 2047, 123)
            self.assertEqual(change_layout("MQD001", changed, field, old), self.raw)
        for key, value in (("width", "0"), ("height", "2048"), ("x", "2047")):
            with self.assertRaises(ValueError):
                change_layout("MQD001", self.raw, "layout-window-1-" + key, value)

    def test_inventory_distinguishes_dimensions_from_direct_fields(self):
        x = vfa_instances(0x6b4790, 4)[0]
        width = vfa_instances(0x6b4878, 4)[0]
        border = vfa_instances(0x6b4960, 4)[0]
        self.assertEqual(x["layout_bit_offset"], 0)
        self.assertIsNone(width["layout_bit_offset"])
        self.assertEqual(width["encoding"], "right = x + width - 1")
        self.assertEqual(border["layout_bit_offset"], 0x1ad)
