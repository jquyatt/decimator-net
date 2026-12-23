"""Custom geometry restoration is confined to offline fixture sessions."""
import unittest

from decimator_net.ucp_fixture import FixtureSession, custom_graticule_baselines, testable_controls


class CustomGraticuleRestoreTests(unittest.TestCase):
    def test_custom_baselines_round_trip_without_touching_adjacent_bytes(self):
        for prefix in ("CPA", "KPA", "MQD", "VPA"):
            raw = bytearray(b"GW" + bytes([0xa5]) * 510)
            if prefix in ("CPA", "KPA"):
                raw[0x51:0x55] = bytes([12, 14, 180, 182])
                raw[0x56:0x5a] = bytes([22, 24, 170, 172])
                name = "graticule-preset"
            else:
                raw[0x80:0x88] = bytes([12, 14, 180, 182, 22, 24, 170, 172])
                name = "window-1-graticule-preset"
            serial = prefix + "001"
            session = FixtureSession({serial: raw})
            probe = next(r for r in testable_controls(serial, raw) if r["field"] == name)
            self.assertTrue(probe["fixture_testable"])
            self.assertEqual(probe["restore"], "saved local geometry")
            row = next(r for r in session.rows[serial] if r["field"] == name)
            self.assertEqual(row["value"], "local-baseline")
            self.assertTrue(row["editable"])
            for value in ("letterbox", "pillarbox", "anamorphic", "local-baseline"):
                session.change(serial, name, value)
                row = next(r for r in session.rows[serial] if r["field"] == name)
                self.assertEqual(row["value"], value)
            self.assertEqual(session.images[serial], raw)
            with self.assertRaises(ValueError):
                session.change(serial, name, "arbitrary-hex")
            self.assertEqual(session.images[serial], raw)

    def test_invalid_geometry_and_unsupported_window_not_snapshotted(self):
        raw = b"GW" + bytes([255]) * 510
        self.assertFalse(custom_graticule_baselines("MQD", raw))
        self.assertFalse(custom_graticule_baselines("CPA", raw))
        self.assertFalse(custom_graticule_baselines("LXA", raw))
        session = FixtureSession({"MQD001": raw})
        with self.assertRaises(ValueError):
            session.change("MQD001", "window-1-graticule-preset", "letterbox")
