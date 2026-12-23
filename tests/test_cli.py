import unittest
from unittest.mock import patch

import decimctl

from decimator_net.cli import hx_configuration, poll


class HXAudioMeterDecodeTests(unittest.TestCase):
    def test_audio_meter_bits_do_not_change_graticule_flags(self):
        raw = bytearray(0x200)
        raw[0x60] = 0x05  # Group 1 and Group 3 enabled.
        raw[0x61] = 0x80 | 0x40 | 0x08 | 0x05  # Scale, transparency, combination, style.
        registers = decimctl.protocol.CPA_HX_V2_Registers.from_buffer_copy(raw)

        configuration = hx_configuration(registers)

        meters = configuration["audio_meters"]
        self.assertEqual(meters["groups_enabled"], [True, False, True, False])
        self.assertTrue(meters["scale_enabled"])
        self.assertEqual(meters["style_code"], 5)
        self.assertEqual(meters["combination_code"], 1)
        self.assertEqual(meters["transparency_code"], 2)
        self.assertEqual(meters["transparency_options_by_code"][2], "25%")
        self.assertEqual(meters["bar_scale_options"][0], "AES/EBU")
        self.assertEqual(meters["bar_thickness"], 2)
        self.assertEqual(meters["margin_percent"], 0)
        self.assertFalse(configuration["graticules"]["safe_action_enabled"])
        self.assertFalse(configuration["graticules"]["safe_title_enabled"])
        self.assertFalse(configuration["graticules"]["centre_cross_enabled"])

    def test_background_raw_values_expose_menu_choice_indexes(self):
        raw = bytearray(0x200)
        raw[0x47] = 24
        raw[0x42] = 31
        registers = decimctl.protocol.CPA_HX_V2_Registers.from_buffer_copy(raw)

        configuration = hx_configuration(registers)

        self.assertEqual(configuration["umd_background_code"], 24)
        self.assertEqual(configuration["umd_background_option_code"], 17)
        self.assertEqual(configuration["input_format_background_code"], 31)
        self.assertEqual(configuration["input_format_background_option_code"], 24)

    def test_outside_safe_action_color_raw_values_expose_menu_choice_indexes(self):
        raw = bytearray(0x200)
        raw[0x5b] = 18  # Green (Transparent 25%) uses menu index 11 → raw 18.
        registers = decimctl.protocol.CPA_HX_V2_Registers.from_buffer_copy(raw)

        configuration = hx_configuration(registers)

        self.assertEqual(configuration["graticules"]["outside_safe_action_color_code"], 11)
        self.assertEqual(configuration["graticules"]["outside_safe_action_color_options"][11], "Green (Transparent 25%)")

        raw[0x5b] = 2  # Values 1–7 are not menu entries.
        registers = decimctl.protocol.CPA_HX_V2_Registers.from_buffer_copy(raw)
        configuration = hx_configuration(registers)
        self.assertEqual(configuration["graticules"]["outside_safe_action_color_code"], 255)


class DevicePollingTests(unittest.TestCase):
    def test_known_device_returns_online_after_disappearing_and_rediscovering(self):
        serial = "CLD001"
        previous = {
            "serial": serial,
            "model": "MD-HX",
            "online": True,
            "last_seen_at": "2026-11-17T22:00:00+00:00",
            "inputs": {"hdmi": {"display": "HD 1920x1080i59.94"}},
            "error": None,
        }
        discovered = [(b"Decimator", b"MD-HX", serial.encode("ascii"))]
        recovered = dict(previous, online=True, error=None, observed_at="later")

        with patch("decimator_net.cli.decimctl.list_devices",
                   side_effect=[[], discovered]) as list_devices, \
                patch("decimator_net.cli.read_device", return_value=recovered) as read_device:
            offline_snapshot = poll({serial: previous})
            self.assertIsNone(offline_snapshot["discovery_error"])
            self.assertEqual(len(offline_snapshot["devices"]), 1)
            offline = offline_snapshot["devices"][0]
            self.assertFalse(offline["online"])
            self.assertEqual(offline["error"], "USB device not found")
            self.assertEqual(offline["last_seen_at"], previous["last_seen_at"])

            recovered_snapshot = poll({offline["serial"]: offline})

        self.assertEqual(len(recovered_snapshot["devices"]), 1)
        self.assertTrue(recovered_snapshot["devices"][0]["online"])
        self.assertIsNone(recovered_snapshot["devices"][0]["error"])
        self.assertEqual(list_devices.call_count, 2)
        read_device.assert_called_once_with(serial, "MD-HX")


if __name__ == "__main__":
    unittest.main()
