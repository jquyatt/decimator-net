from pathlib import Path
import unittest

from decimator_net.ucp_fixture import FixtureSession, identity_rows


class IdentityReaderTests(unittest.TestCase):
    def test_decodes_only_name_and_never_writes(self):
        image = b"GW" + bytes(510)
        eeprom = bytearray(b"S" * 128)
        eeprom[92:108] = b"Camera 7\0ignored"
        original = bytes(eeprom)
        session = FixtureSession({"CLD001": image}, identities={"CLD001": eeprom})
        rows = session.status()["devices"][0]["configuration"]["ucp_controls"]
        row = next(r for r in rows if r["field"] == "custom-name")
        self.assertEqual(row["value"], "Camera 7")
        self.assertFalse(row["editable"])
        self.assertFalse(row["fixture_testable"])
        with self.assertRaises(ValueError):
            session.change("CLD001", "custom-name", "Other")
        self.assertEqual(session.images["CLD001"], image)
        self.assertEqual(bytes(eeprom), original)

    def test_snapshot_boundaries_and_missing_identity(self):
        for size in (0, 127, 129):
            with self.assertRaises(ValueError):
                identity_rows(bytes(size))
        raw = bytearray(128)
        raw[92:108] = b"ABCDEFGHIJKLMNOP"
        self.assertEqual(identity_rows(raw)[0]["value"], "ABCDEFGHIJKLMNOP")
        raw[92] = 0xff
        self.assertEqual(identity_rows(raw)[0]["value"][0], "\ufffd")
        with self.assertRaises(ValueError):
            FixtureSession({"CLD001": b"GW" + bytes(510)}, identities={"KPA001": raw})
        session = FixtureSession({"CLD001": b"GW" + bytes(510)})
        rows = session.status()["devices"][0]["configuration"]["ucp_controls"]
        self.assertNotIn("custom-name", {r["field"] for r in rows})
