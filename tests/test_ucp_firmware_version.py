import unittest
from unittest.mock import patch

from decimator_net import cli, fleet
from decimator_net.ucp_fixture import FixtureSession, control_rows


class FirmwareVersionTests(unittest.TestCase):
    def test_companion_firmware_feedback_for_every_prefix(self):
        raw = bytearray(b"GW" + bytes(510))
        raw[2:6] = bytes.fromhex("a1 02 b2 13")
        for prefix in fleet.MODELS:
            with self.subTest(prefix=prefix):
                rows = {row["field"]: row for row in control_rows(prefix, raw)}
                version = rows["firmware-version"]
                self.assertEqual((version["ucp_label"], version["value"], version["editable"]),
                                 ("Firmware Version", "2.19", False))
                session = FixtureSession({prefix + "001": raw})
                with self.assertRaises(ValueError):
                    session.change(prefix + "001", "firmware-version", "3.0")
                self.assertEqual(session.images[prefix + "001"], bytes(raw))

    def test_stock_version_bytes_across_register_layouts(self):
        raw = bytearray(512)
        raw[:6] = bytes.fromhex("47 57 a1 02 b2 13")
        self.assertEqual(fleet.ucp_register_version(raw), "2.19")
        for name in ("CPA_Registers", "KPA_Registers", "VFA_Registers"):
            registers = getattr(fleet.decimctl.protocol, name).from_buffer_copy(raw)
            self.assertEqual(fleet.status(registers)["register_version"], "2.19")
        with self.assertRaises(ValueError):
            fleet.ucp_register_version(b"GW")

    @patch.object(cli.decimctl, "Device")
    @patch.object(cli.decimctl, "status_snapshot")
    @patch.object(cli, "input_status", return_value=None)
    def test_status_entry_point_uses_stock_version(self, _, snapshot, factory):
        raw = bytearray(512)
        raw[:6] = bytes.fromhex("47 57 a1 02 b2 13")
        device = factory.return_value.__enter__.return_value
        device.serial, device.desc, device.custom_name = b"KPA001", b"12G-CROSS", b""
        device.registers = fleet.decimctl.protocol.KPA_Registers.from_buffer_copy(raw)
        snapshot.return_value = {"firmware_version": "41217.5042", "inputs": {}}
        result = cli.read_device("KPA001", "12G-CROSS")
        self.assertEqual((result["firmware"], result["register_version"]), ("2.19", "2.19"))
