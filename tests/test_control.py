import unittest
from unittest.mock import patch

import decimctl
from decimator_net.control import set_hx_1080i_as_psf, set_hx_flip, set_hx_hdmi_output_source, set_hx_hdmi_output_type, set_hx_horizontal_filter, set_hx_input_format_background, set_hx_input_format_foreground, set_hx_input_format_overlay, set_hx_motion_detect_level, set_hx_output_1_loop, set_hx_output_3g_b, set_hx_sdi_output_source, set_hx_scaler_output_format, set_hx_scaler_reference, set_hx_scaler_source, set_hx_umd_background, set_hx_umd_foreground, set_lx_output_mode


class FakeRegisters:
    magic = b"GW"
    LXA_Out = 0xA0


class FakeDevice:
    serial = b"LXA001"
    desc = b"MD-LX"
    registers = FakeRegisters()

    def __init__(self, serial):
        self.requested_serial = serial

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def set_lx_output_mode(self, mode):
        self.registers.LXA_Out = (self.registers.LXA_Out & ~3) | mode

    def set_hx_v2_hdmi_output_source(self, source):
        self.registers.HO_Source = source

    def set_hx_v2_sdi_output_source(self, source):
        self.registers.SO_Source = source

    def set_hx_v2_output_3g_b(self, level):
        self.registers.OUT_3G_B = level

    def set_hx_v2_output_1_loop(self, enabled):
        self.registers.Loop_Enable = enabled

    def set_hx_v2_hdmi_output_type(self, code):
        self.registers.HO_Type = code

    def set_hx_v2_scaler_reference(self, reference):
        self.registers.scaler_reference = reference

    def set_hx_v2_1080i_as_psf(self, enabled):
        self.registers.PSFINEnable = enabled

    def set_hx_v2_flip(self, axis, enabled):
        setattr(self.registers, f"{axis}_flip", enabled)

    def set_hx_v2_horizontal_filter(self, code):
        self.registers.horizontal_filter = ("auto", "none", "low", "medium", "high")[code]

    def set_hx_v2_motion_detect_level(self, level):
        self.registers.motion_detect_level = level

    def set_hx_v2_scaler_output_format(self, code):
        self.registers.DUCFormat = code

    def set_hx_v2_scaler_source(self, source):
        self.registers.DUC_Source = source

    def set_hx_v2_umd_foreground(self, code):
        self.registers.UMDForeground = code

    def set_hx_v2_umd_background(self, code):
        self.registers.UMDBackground = decimctl.protocol.CPA_HX_V2_UMD_BACKGROUND_MENU_TO_RAW[code]

    def set_hx_v2_input_format_overlay(self, code):
        self.registers.input_format_overlay = code

    def set_hx_v2_input_format_foreground(self, code):
        self.registers.input_format_foreground = code

    def set_hx_v2_input_format_background(self, code):
        self.registers.input_format_background = decimctl.protocol.CPA_HX_V2_UMD_BACKGROUND_MENU_TO_RAW[code]


class ControlTests(unittest.TestCase):
    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_lx_write_preserves_other_bits_and_checks_readback(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-LX", b"LXA001")]
        read_device.return_value = {"configuration": {"output_mode": "HDMI to HDMI and SDI"}}
        FakeDevice.desc = b"MD-LX"
        FakeDevice.serial = b"LXA001"
        FakeDevice.registers = FakeRegisters()
        result = set_lx_output_mode("LXA001", 3)
        self.assertEqual(FakeDevice.registers.LXA_Out, 0xA3)
        self.assertEqual(result["configuration"]["output_mode"], "HDMI to HDMI and SDI")

    def test_invalid_mode_rejected_before_usb(self):
        with self.assertRaises(ValueError):
            set_lx_output_mode("LXA001", True)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_route_uses_upstream_write(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        read_device.return_value = {"configuration": {"hdmi_output_source": "hdmi_input"}}
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        set_hx_hdmi_output_source("CLD001", 1)
        self.assertEqual(FakeDevice.registers.HO_Source, 1)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_sdi_route_checks_readback(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        read_device.return_value = {"configuration": {"sdi_output_source": "hdmi_input"}}
        set_hx_sdi_output_source("CLD001", 1)
        self.assertEqual(FakeDevice.registers.SO_Source, 1)
        read_device.return_value = {"configuration": {"sdi_output_source": "scaler"}}
        with self.assertRaisesRegex(RuntimeError, "did not retain"):
            set_hx_sdi_output_source("CLD001", 1)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_3g_level_checks_readback(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        read_device.return_value = {"configuration": {"output_3g_b": True}}
        set_hx_output_3g_b("CLD001", 1)
        self.assertEqual(FakeDevice.registers.OUT_3G_B, 1)
        read_device.return_value = {"configuration": {"output_3g_b": False}}
        with self.assertRaisesRegex(RuntimeError, "did not retain"):
            set_hx_output_3g_b("CLD001", 1)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_output_1_loop_checks_readback(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        read_device.return_value = {"configuration": {"loop_enable": False}}
        set_hx_output_1_loop("CLD001", 0)
        self.assertEqual(FakeDevice.registers.Loop_Enable, 0)
        read_device.return_value = {"configuration": {"loop_enable": True}}
        with self.assertRaisesRegex(RuntimeError, "did not retain"):
            set_hx_output_1_loop("CLD001", 0)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_hdmi_type_checks_readback(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        read_device.return_value = {"configuration": {"hdmi_output_type": "HDMI_YCbCr_422_2ch"}}
        set_hx_hdmi_output_type("CLD001", 3)
        self.assertEqual(FakeDevice.registers.HO_Type, 3)
        read_device.return_value = {"configuration": {"hdmi_output_type": "HDMI_RGB_444_2ch"}}
        with self.assertRaisesRegex(RuntimeError, "did not retain"):
            set_hx_hdmi_output_type("CLD001", 3)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_reference_checks_readback(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        read_device.return_value = {"configuration": {"scaler_reference": "free_run"}}
        set_hx_scaler_reference("CLD001", 1)
        self.assertEqual(FakeDevice.registers.scaler_reference, 1)
        read_device.return_value = {"configuration": {"scaler_reference": "source"}}
        with self.assertRaisesRegex(RuntimeError, "did not retain"):
            set_hx_scaler_reference("CLD001", 1)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_1080i_psf_checks_readback(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        read_device.return_value = {"configuration": {"psf_in_enable": True}}
        set_hx_1080i_as_psf("CLD001", 1)
        self.assertEqual(FakeDevice.registers.PSFINEnable, 1)
        read_device.return_value = {"configuration": {"psf_in_enable": False}}
        with self.assertRaisesRegex(RuntimeError, "did not retain"):
            set_hx_1080i_as_psf("CLD001", 1)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_flip_checks_readback(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        read_device.return_value = {"configuration": {"horizontal_flip": True}}
        set_hx_flip("CLD001", "horizontal", 1)
        self.assertEqual(FakeDevice.registers.horizontal_flip, 1)
        read_device.return_value = {"configuration": {"horizontal_flip": False}}
        with self.assertRaisesRegex(RuntimeError, "did not retain"):
            set_hx_flip("CLD001", "horizontal", 1)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_horizontal_filter_checks_readback(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        read_device.return_value = {"configuration": {"horizontal_filter": "high"}}
        set_hx_horizontal_filter("CLD001", 4)
        self.assertEqual(FakeDevice.registers.horizontal_filter, "high")
        read_device.return_value = {"configuration": {"horizontal_filter": "auto"}}
        with self.assertRaisesRegex(RuntimeError, "did not retain"):
            set_hx_horizontal_filter("CLD001", 4)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_motion_detect_level_checks_readback(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        read_device.return_value = {"configuration": {"motion_detect_level": 512}}
        set_hx_motion_detect_level("CLD001", 512)
        self.assertEqual(FakeDevice.registers.motion_detect_level, 512)
        with self.assertRaises(ValueError):
            set_hx_motion_detect_level("CLD001", 1024)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_scaler_format_uses_upstream_write(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        read_device.return_value = {"configuration": {"scaler_output_format": "HD 1920x1080i50"}}
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        set_hx_scaler_output_format("CLD001", 14)
        self.assertEqual(FakeDevice.registers.DUCFormat, 14)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_scaler_source_uses_upstream_write(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        read_device.return_value = {"configuration": {"scaler_source": "sdi_input"}}
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        set_hx_scaler_source("CLD001", 0)
        self.assertEqual(FakeDevice.registers.DUC_Source, 0)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_umd_palette_writes_check_fresh_codes(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        read_device.return_value = {"configuration": {"umd_foreground_code": 21}}
        set_hx_umd_foreground("CLD001", 21)
        self.assertEqual(FakeDevice.registers.UMDForeground, 21)
        read_device.return_value = {"configuration": {"umd_background_code": 24}}
        set_hx_umd_background("CLD001", 17)
        self.assertEqual(FakeDevice.registers.UMDBackground, 24)
        read_device.return_value = {"configuration": {"umd_background_code": 8}}
        with self.assertRaisesRegex(RuntimeError, "did not retain"):
            set_hx_umd_background("CLD001", 17)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_input_format_overlay_checks_fresh_code(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        read_device.return_value = {"configuration": {"input_format_overlay_code": 2}}
        set_hx_input_format_overlay("CLD001", 2)
        self.assertEqual(FakeDevice.registers.input_format_overlay, 2)
        read_device.return_value = {"configuration": {"input_format_overlay_code": 0}}
        with self.assertRaisesRegex(RuntimeError, "did not retain"):
            set_hx_input_format_overlay("CLD001", 2)

    @patch("decimator_net.control.read_device")
    @patch("decimator_net.control.decimctl.Device", FakeDevice)
    @patch("decimator_net.control.decimctl.list_devices")
    def test_hx_input_format_palette_writes_check_fresh_codes(self, list_devices, read_device):
        list_devices.return_value = [(b"Decimator", b"MD-HX", b"CLD001")]
        FakeDevice.desc = b"MD-HX"
        FakeDevice.serial = b"CLD001"
        FakeDevice.registers = FakeRegisters()
        read_device.return_value = {"configuration": {"input_format_foreground_code": 21}}
        set_hx_input_format_foreground("CLD001", 21)
        self.assertEqual(FakeDevice.registers.input_format_foreground, 21)
        read_device.return_value = {"configuration": {"input_format_background_code": 24}}
        set_hx_input_format_background("CLD001", 17)
        self.assertEqual(FakeDevice.registers.input_format_background, 24)
        read_device.return_value = {"configuration": {"input_format_background_code": 8}}
        with self.assertRaisesRegex(RuntimeError, "did not retain"):
            set_hx_input_format_background("CLD001", 17)


if __name__ == "__main__":
    unittest.main()
