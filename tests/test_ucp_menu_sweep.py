"""Exercise every small advertised scalar menu on each model fixture."""
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from decimator_net.ucp_fixture import FixtureSession


class MenuSweepTests(unittest.TestCase):
    def test_scalar_menus_change_and_restore(self):
        raw = bytearray(b"GW" + bytes(510))
        raw[0x7c] = 0xa6
        baseline = bytes(raw)
        for prefix in sorted(fleet.MODELS):
            serial = prefix + "001"
            rows = FixtureSession.advertised_rows(serial, baseline)
            for row in rows:
                field = row["field"]
                if (not row["editable"] or (field.startswith("window-") and field.split("-")[1].isdigit())
                        or row["type"] != "select" or len(row["options"]) > 64):
                    continue
                for option in row["options"]:
                    with self.subTest(prefix=prefix, field=field, value=option["value"]):
                        device = FixtureBackend(serial, baseline)
                        fleet.set_control(serial, field, option["value"], backend=device)
                        self.assertEqual(fleet.decode_controls(prefix, device.raw)[field], option["value"])
                        if field in fleet.fields_for(prefix):
                            _, address, mask, _ = fleet.fields_for(prefix)[field]
                            self.assertEqual((device.raw[address] ^ baseline[address]) & ~mask, 0)
                            self.assertEqual(device.raw[:address], baseline[:address])
                            self.assertEqual(device.raw[address+1:], baseline[address+1:])
                        fleet.set_control(serial, field, row["value"], backend=device)
                        self.assertEqual(bytes(device.raw), baseline)
