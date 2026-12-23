import unittest

from decimator_net.ucp_fixture import columns_valid, normalize_columns


class ColumnNormalizationTests(unittest.TestCase):
    def test_native_adjustments(self):
        base = {"window-4c": 186, "window-50": 295, "window-54": 980,
                "window-58": 17, "window-59": 5}
        expected = dict(base, **{"window-50": 549, "window-54": 180})
        self.assertEqual(normalize_columns(base, 0), expected)
        self.assertFalse(columns_valid(base, 0))
        self.assertTrue(columns_valid(expected, 0))

    def test_frame_clamp_and_mode_limits(self):
        base = {"window-4c": 802, "window-50": 708, "window-54": 1027,
                "window-58": 16, "window-59": 1}
        self.assertEqual(normalize_columns(base, 0),
                         dict(base, **{"window-4c": 372, "window-50": 719, "window-54": 380}))
        for mode, limit in enumerate((8, 10, 13, 15)):
            fields = dict(base, **{"window-59": 15})
            self.assertEqual(normalize_columns(fields, mode)["window-59"], limit)
        self.assertFalse(columns_valid(base, None))
        with self.assertRaises(ValueError):
            normalize_columns(base, 4)

    def test_horizontal_and_vertical_boundaries(self):
        fields = {"window-4c": 10, "window-50": 100, "window-54": 430,
                  "window-58": 0, "window-59": 0}
        self.assertTrue(columns_valid(fields, 0))
        self.assertEqual(normalize_columns(dict(fields, **{"window-50": 99}), 0)["window-50"], 101)
        self.assertEqual(normalize_columns(dict(fields, **{"window-54": 431}), 0)["window-54"], 430)
