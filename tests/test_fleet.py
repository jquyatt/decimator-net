import unittest
from unittest.mock import patch

from decimator_net import fleet


class FleetTests(unittest.TestCase):
    def setUp(self):
        original = fleet.set_control
        self.backend_patch = patch.object(fleet, "set_control",
                                          side_effect=lambda *a: original(*a, backend=fleet.decimctl))
        self.backend_patch.start()
        self.addCleanup(self.backend_patch.stop)

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_converter_candidate_cli_restore(self, devices, factory):
        import contextlib
        import io
        import json
        from unittest.mock import PropertyMock
        from decimator_net import cli

        device = factory.return_value.__enter__.return_value
        for prefix, layout in (("KPA", "KPA"), ("CLD", "CPA_HX_V2"), ("CPA", "CPA")):
            cls = getattr(fleet.decimctl.protocol, layout + "_Registers")
            raw = bytearray(b"GW" + bytes([0xa0])*510)
            type(device).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))
            type(device).raw_registers = PropertyMock(side_effect=lambda: bytes(raw))
            device.serial, device.desc = (prefix+"001").encode(), fleet.MODELS[prefix].encode()
            devices.return_value = [(b"Decimator", device.desc, device.serial)]
            device.fpga_write_bytes.side_effect = lambda addr, data: raw.__setitem__(slice(addr, addr+len(data)), data)
            for name in ("converter-format", "horizontal-filter", "converter-test-pattern", "motion-detect",
                         "overlay-target", "converter-hdmi-type", "recognise-psf"):
                if name != "motion-detect" and (name not in fleet.fields_for(prefix)
                        or prefix not in fleet.fields_for(prefix)[name][0]):
                    continue
                if name == "motion-detect":
                    target = "513"
                else:
                    choices = fleet.fields_for(prefix)[name][3]
                    initial = next(iter(choices))
                    target = list(choices)[-1]
                    address, mask = fleet.fields_for(prefix)[name][1:3]
                    raw[address] = (raw[address] & ~mask) | choices[initial]
                original = bytes(raw)
                initial = fleet.decode_controls(prefix, raw)[name]
                self.assertEqual(fleet.set_control(device.serial.decode(), name, target)["value"], target)
                self.assertEqual(fleet.decode_controls(prefix, raw)[name], target)
                fleet.set_control(device.serial.decode(), name, initial)
                self.assertEqual(bytes(raw), original, (prefix, name))

    def test_layouts(self):
        for family in ("CPA", "CPA_HX_V2", "CPA_LX", "KPA", "VFA"):
            layout = getattr(fleet.decimctl.protocol, family + "_Registers")
            raw = bytearray(512)
            with self.assertRaises(ValueError):
                fleet.status(layout.from_buffer_copy(raw))
            raw[:2] = b"GW"
            raw[0x36] = 0xe5
            data = fleet.status(layout.from_buffer_copy(raw))
            if family == "VFA":
                self.assertEqual(data["multiview"]["layout_code"], 5)
            else:
                self.assertEqual(len(data["inputs"]), 3 if family == "KPA" else 2)

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_scan(self, devices, device):
        devices.return_value = [
            (b"FTDI", b"Adapter", b"CPA001"),
            (b"Decimator", b"12G-CROSS", b"KPA002"),
            (b"Decimator", b"MX-HX", b"CLF003"),
        ]
        device.side_effect = OSError("busy")
        rows = list(fleet.scan())
        self.assertEqual([r["status"] for r in rows], ["error", "identity_only"])
        device.assert_called_once_with(serial="KPA002")

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_controls(self, devices, factory):
        from unittest.mock import PropertyMock
        device = factory.return_value.__enter__.return_value
        for name, (prefixes, offset, mask) in fleet.CONTROLS.items():
            for prefix in prefixes:
                serial = prefix + "001"
                device.serial = serial.encode()
                device.desc = fleet.MODELS[prefix].encode()
                devices.return_value = [(b"Decimator", device.desc, device.serial)]
                layout = ("CPA_HX_V2" if prefix == "CLD" else
                          "KPA" if prefix in fleet.KPA_FAMILY else
                          "VFA" if prefix in fleet.MULTIVIEWERS else "CPA")
                cls = getattr(fleet.decimctl.protocol, layout + "_Registers")
                raw = bytearray(b"GW" + bytes([255]) * 510)
                type(device).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))

                def write(address, data):
                    raw[address] = data[0]

                device.fpga_write_bytes.side_effect = write
                device.fpga_write_bytes.reset_mock()
                self.assertTrue(fleet.set_control(serial, name, "off")["changed"])
                self.assertEqual(raw[offset], 255 ^ mask)
                self.assertFalse(fleet.set_control(serial, name, "off")["changed"])
                device.fpga_write_bytes.assert_called_once_with(offset, bytes([255 ^ mask]))
                fleet.set_control(serial, name, "on")
                self.assertEqual(raw[offset], 255)
                device.fpga_write_bytes.side_effect = None
                with self.assertRaisesRegex(RuntimeError, "readback"):
                    fleet.set_control(serial, name, "off")
        with self.assertRaises(ValueError):
            fleet.set_control("LXA001", "flip-horizontal", "on")

    def test_driver_fields(self):
        fields = {"psf-input": "PSFINEnable", "output-3g-b": "OUT_3G_B",
                  "flip-horizontal": "DUC_H_FLIP_EN", "flip-vertical": "DUC_V_FLIP_EN",
                  "multiview": "OutputMultiViewer"}
        for control, (prefixes, offset, mask) in fleet.CONTROLS.items():
            for prefix in prefixes:
                family = ("KPA" if prefix in fleet.KPA_FAMILY else
                          "VFA" if prefix in fleet.MULTIVIEWERS else "CPA")
                if prefix in fleet.KPA_FAMILY and control != "psf-input":
                    self.assertEqual((offset, mask), {
                        "output-3g-b": (0x2c, 1), "flip-horizontal": (0x2d, 1),
                        "flip-vertical": (0x2d, 2)}[control])
                    continue
                cls = getattr(fleet.decimctl.protocol, family + "_Registers")
                raw = bytearray(512)
                raw[offset] = mask
                self.assertEqual(getattr(cls.from_buffer_copy(raw), fields[control]), 1)
        with self.assertRaises(ValueError):
            fleet.set_control("LXA001", "flip-horizontal", "on")

    def test_wire_transactions(self):
        from unittest.mock import Mock, call
        driver = fleet.decimctl.Device
        device = Mock()
        start = bytes.fromhex("00 40 00 40 48 48 40 00")
        stop = bytes.fromhex("00 40 48")
        zero = bytes.fromhex("00 40 00")
        one = bytes.fromhex("08 48 08")
        driver.fpga_write_bytes(device, 0x20, b"\x01")
        device.clock_raw_bytes.assert_called_once_with(
            start + zero * 9 + one + zero * 13 + one + stop)
        device.reset_mock()
        device.clock_raw_bytes.side_effect = [
            b"", b"".join(bytes([0, 0, b, b]) for b in [8, 0, 8, 0, 0, 8, 0, 8]),
            b"", b""]
        self.assertEqual(driver.fpga_read_bytes(device, 0, 1), b"\xa5")
        self.assertEqual(device.method_calls, [
            call.clock_raw_bytes(start + zero * 15 + one), call.flush(),
            call.ftdi_fn.ftdi_set_bitmode(64, 4),
            call.clock_raw_bytes(bytes.fromhex("00 40 40 00") * 8),
            call.clock_raw_bytes(b"\x00"), call.ftdi_fn.ftdi_set_bitmode(72, 4),
            call.clock_raw_bytes(stop)])

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_routing(self, devices, factory):
        from unittest.mock import PropertyMock
        d = factory.return_value.__enter__.return_value
        d.serial, d.desc = b"CPB001", b"MD-CROSS 2"
        devices.return_value = [(b"Decimator", d.desc, d.serial)]
        raw = bytearray(b"GW" + bytes([0xfc]) * 510)
        cls = fleet.decimctl.protocol.CPA_Registers
        type(d).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))
        d.fpga_write_bytes.side_effect = lambda addr, data: raw.__setitem__(addr, data[0])
        for name, field in (("sdi-output", "SO_Source"), ("hdmi-output", "HO_Source")):
            for source, expected in (("hdmi", 1), ("scaler", 2), ("sdi", 0)):
                fleet.set_control("CPB001", name, source)
                self.assertEqual(raw[getattr(cls, field).offset], 0xfc | expected)
        with self.assertRaises(ValueError):
            fleet.set_control("CPB001", "sdi-output", "on")

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_kpa_shared_byte(self, devices, factory):
        from unittest.mock import PropertyMock
        d = factory.return_value.__enter__.return_value
        d.serial, d.desc = b"KPA001", b"12G-CROSS"
        devices.return_value = [(b"Decimator", d.desc, d.serial)]
        raw = bytearray(b"GW" + bytes(510))
        raw[0x33] = 0xe0
        cls = fleet.decimctl.protocol.KPA_Registers
        type(d).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))
        d.fpga_write_bytes.side_effect = lambda addr, data: raw.__setitem__(addr, data[0])
        for control, value, expected in (
                ("scaler-source", "hdmi", 0xe1), ("scaler-reference", "sdi", 0xe5),
                ("genlock", "always", 0xf5), ("genlock", "if-present", 0xed),
                ("scaler-reference", "free-run", 0xeb), ("genlock", "off", 0xe3)):
            fleet.set_control("KPA001", control, value)
            self.assertEqual(raw[0x33], expected)
            self.assertEqual(fleet.decode_controls("KPA", raw)[control], value)
        with self.assertRaises(ValueError):
            fleet.set_control("CPB001", "genlock", "always")

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_vfa_window_boundaries(self, devices, factory):
        from unittest.mock import PropertyMock
        d = factory.return_value.__enter__.return_value
        d.serial, d.desc = b"VPA001", b"DMON-16S"
        devices.return_value = [(b"Decimator", d.desc, d.serial)]
        raw = bytearray(b"GW" + bytes(510))
        raw[0x38] = 0xa3
        raw[0x4f] = 0x80
        cls = fleet.decimctl.protocol.VFA_Registers
        type(d).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))
        def write(addr, data):
            raw[addr:addr+len(data)] = data
        d.fpga_write_bytes.side_effect = write
        for key, value, addr, expected in [
            ("1-source", "16", 0x38, b"\xaf"), ("2-source", "1", 0x38, b"\x0f"),
            ("15-meter-right", "2", 0x77, b"\x08"),
            ("16-meter-left", "1", 0x77, b"\x18"),
            ("16-meter-right", "2", 0x77, b"\x98"),
            ("8-umd", "on", 0x63, b"\x80"), ("9-umd", "on", 0x64, b"\x01"),
            ("16-tsl", "127", 0x4f, b"\xff"), ("16-text", "Cam", 0x1f0, b"Cam"+bytes(13))
        ]:
            name = "window-"+key
            fleet.set_control("VPA001", name, value)
            d.fpga_write_bytes.assert_called_with(addr, expected)
            self.assertEqual(fleet.decode_controls("VPA", raw)[name], value)
        for key, value in [("5-text", "test"), ("1-source", "5"), ("0-tsl", "0"),
                           ("1-tsl", "128"), ("1-text", "x"*17), ("1-text", "a\nb")]:
            with self.assertRaises(ValueError):
                fleet.window_field("MQD", "window-"+key, value)

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_output_selector(self, devices, factory):
        from unittest.mock import PropertyMock
        d = factory.return_value.__enter__.return_value
        d.serial, d.desc = b"MQD001", b"DMON-QUAD"
        devices.return_value = [(b"Decimator", d.desc, d.serial)]
        raw = bytearray(b"GW"+bytes(510))
        raw[0x31] = 0xe0
        cls = fleet.decimctl.protocol.VFA_Registers
        type(d).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))
        d.fpga_write_bytes.side_effect = lambda addr, data: raw.__setitem__(addr, data[0])
        for field, value, addr, expected in [
            ("output","4",0x31,0xe7), ("multiview","off",0x31,0xe7),
            ("multiview","on",0x31,0xe0), ("multiview","off",0x31,0xe1),
            ("output","multiview",0x31,0xe0), ("window-count","4",0x35,3),
            ("layout","32",0x36,31), ("fullscreen-scaled","on",0x34,1),
            ("multiview-reference","4",0x33,7), ("multiview-audio","4",0x37,3),
            ("audio-source-id","always",0x37,0x23), ("multiview-audio","2",0x37,0x21),
            ("tally-transparency","0",0x6f,3), ("tally-transparency","50",0x6f,1),
            ("background-colour","red",0x54,4), ("border-colour","white",0x55,7),
            ("umd-foreground","black-50",0x60,8), ("umd-background","white-0",0x61,31),
            ("format-foreground","red-25",0x51,20), ("format-background","none",0x52,0),
            ("outside-safe-action-colour","blue-50",0x65,9),
            ("safe-action-colour","green-25",0x66,18), ("safe-title-colour","cyan-0",0x67,27),
            ("centre-cross-colour","magenta-0",0x68,29),
            ("lcd-off-time","never",0x5a,7), ("return-to-status-time","30s",0x5b,2),
            ("demo-cycle-type","layouts",0x5c,3), ("demo-cycle-time","256",0x5d,255),
            ("meter-combination","bar-and-float",0x7c,6), ("meter-transparency","25",0x7c,22),
            ("meter-show-scale","on",0x7c,23), ("meter-scale","nordic",0x7c,215),
            ("meter-bar-ballistics","iec2",0x7d,2), ("meter-float-ballistics","iec1",0x7d,6),
            ("meter-reference-level","-18",0x7d,22),
            ("meter-yellow-start","18.5",0x7e,37), ("meter-green-start","100",0x7f,200),
            ("input-format","always",0x50,2), ("umd-justify","left",0x62,1)
        ]:
            fleet.set_control("MQD001",field,value)
            self.assertEqual(raw[addr],expected)
            self.assertEqual(fleet.decode_controls("MQD",raw)[field],value)
            self.assertEqual(fleet.status(d.registers)["multiview"]["enabled"],raw[0x31]==0xe0)
        for name, value in [("window-count","5"), ("meter-yellow-start","18.25"), ("meter-green-start","100.5"), ("demo-cycle-time","257"), ("multiview-audio","5"), ("output","5"), ("layout","33")]:
            with self.assertRaises(ValueError):
                fleet.set_control("MQD001",name,value)

    def test_tally_revision_mapping(self):
        from decimator_net.variants import tally_targets

        self.assertEqual(tally_targets("MQD"), (("Border", "Tally Boxes"), 1))
        self.assertEqual(tally_targets("VFA")[1], 3)
        expected = {
            "MQC": (("Border", "Tally Boxes"), 1),
            "MQD": (("Border", "Tally Boxes"), 1),
            "MDA": ((), 0), "MDB": ((), 0),
            "VFA": (("Border", "Outside Safe Action", "Tally Boxes"), 3),
            "VFB": (("Border", "Outside Safe Action", "Tally Boxes"), 3),
            "VLA": (("Border", "Outside Safe Action", "Tally Boxes"), 3),
            "VLB": (("Border", "Outside Safe Action", "Tally Boxes"), 3),
            "VPA": (("Border", "Outside Safe Action", "Tally Boxes"), 3),
            "VPB": (("Border", "Outside Safe Action", "Tally Boxes"), 3),
            "MPA": ((), 0), "MPB": ((), 0),
            "OAA": (("Border", "Outside Safe Action", "Tally Boxes"), 3),
            "OBA": (("Border", "Outside Safe Action", "Tally Boxes"), 1),
        }
        self.assertEqual(set(expected), set(fleet.VFA))
        for prefix, mapping in expected.items():
            self.assertEqual(tally_targets(prefix), mapping)
            if prefix in fleet.TALLY_FIELDS:
                address, mask, choices = fleet.TALLY_FIELDS[prefix]
                self.assertEqual(address, 0x57)
                for label, code in choices.items():
                    raw = bytearray(512)
                    raw[address] = 0xa0 | code
                    self.assertEqual(fleet.decode_controls(prefix, raw)["tally-target"], label)
        for prefix in ("MDA", "MDB", "MPA", "MPB", "OBA"):
            self.assertNotIn(prefix, fleet.TALLY_FIELDS)
        raw = bytearray(512)
        self.assertEqual(fleet.decode_controls("OBA", raw)["tally-target"], "border-or-tally-boxes")
        raw[0x57] = 1
        self.assertEqual(fleet.decode_controls("OBA", raw)["tally-target"], "outside-safe-action")
        with self.assertRaisesRegex(ValueError, "unsupported tally"):
            fleet.set_control("MQD001", "tally-target", "outside-safe-action")

    def test_converter_graticule_fields(self):
        raw = bytearray(512)
        raw[0x50] = 1 | (fleet.OVERLAY_COLOURS["red-25"] << 1)
        raw[0x55] = fleet.OVERLAY_COLOURS["white-0"] << 1
        raw[0x5a] = 1 | (fleet.OVERLAY_COLOURS["blue-50"] << 1)
        raw[0x5b] = fleet.OVERLAY_COLOURS["green-0"]
        raw[0x51:0x55] = bytes((10, 20, 190, 180))
        for prefix in fleet.CONVERTER_GRATICULES:
            values = fleet.decode_controls(prefix, raw)
            self.assertEqual(values["safe-action-enable"], "on")
            self.assertEqual(values["safe-action-colour"], "red-25")
            self.assertEqual(values["safe-title-colour"], "white-0")
            self.assertEqual(values["centre-cross-colour"], "blue-50")
            self.assertEqual(values["outside-safe-action-colour"], "green-0")
            self.assertEqual(values["safe-action-x-start"], "5")
            self.assertEqual(values["safe-action-y-start"], "10")
            self.assertEqual(values["safe-action-x-end"], "95")
            self.assertEqual(values["safe-action-y-end"], "90")
        self.assertNotIn("safe-action-enable", fleet.decode_controls("CLA", raw))
        self.assertEqual(fleet.decode_controls("VFA", raw)["safe-action-colour"], "none")

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_converter_graticule_packed_writes(self, devices, factory):
        from unittest.mock import PropertyMock
        device = factory.return_value.__enter__.return_value
        device.serial, device.desc = b"CPA001", fleet.MODELS["CPA"].encode()
        devices.return_value = [(b"Decimator", device.desc, device.serial)]
        raw = bytearray(b"GW" + bytes(510))
        raw[0x50] = 0x81
        raw[0x51:0x55] = bytes((10, 20, 190, 180))
        cls = fleet.decimctl.protocol.CPA_Registers
        type(device).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))
        device.fpga_write_bytes.side_effect = lambda addr, data: raw.__setitem__(slice(addr, addr+len(data)), data)
        fleet.set_control("CPA001", "safe-action-colour", "red-25")
        self.assertEqual(raw[0x50], 0x81 | (fleet.OVERLAY_COLOURS["red-25"] << 1))
        fleet.set_control("CPA001", "safe-action-enable", "off")
        self.assertEqual(raw[0x50] & 1, 0)
        fleet.set_control("CPA001", "safe-action-x-start", "20.5")
        self.assertEqual(raw[0x51], 41)
        with self.assertRaisesRegex(ValueError, "at least 10"):
            fleet.set_control("CPA001", "safe-action-x-end", "25")
        for preset, geometry in fleet.CONVERTER_GRATICULE_PRESETS.items():
            fleet.set_control("CPA001", "graticule-preset", preset)
            self.assertEqual(raw[0x51:0x55], bytes(geometry[0]))
            self.assertEqual(raw[0x56:0x5a], bytes(geometry[1]))
            self.assertEqual(raw[0x50], (fleet.OVERLAY_COLOURS["red-25"] << 1) | 0x80)
            self.assertEqual(fleet.decode_controls("CPA", raw)["graticule-preset"], preset)

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_converter_overlay_and_meter_writes(self, devices, factory):
        from unittest.mock import PropertyMock
        device = factory.return_value.__enter__.return_value
        device.serial, device.desc = b"CPA001", fleet.MODELS["CPA"].encode()
        devices.return_value = [(b"Decimator", device.desc, device.serial)]
        raw = bytearray(b"GW" + bytes(510))
        raw[0x61], raw[0x64] = 0x80, 0x20
        cls = fleet.decimctl.protocol.CPA_Registers
        type(device).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))
        type(device).raw_registers = PropertyMock(side_effect=lambda: bytes(raw))
        device.fpga_write_bytes.side_effect = lambda addr, data: raw.__setitem__(slice(addr, addr+len(data)), data)
        for name, value in (("meter-combination", "bar"), ("meter-transparency", "25"),
                            ("meter-thickness", "8"), ("meter-margin", "12.5"),
                            ("overlay-text", "Camera 1"), ("input-format", "twenty-seconds"),
                            ("overlay-foreground", "white-0"), ("no-signal-background", "blue")):
            fleet.set_control("CPA001", name, value)
            self.assertEqual(fleet.decode_controls("CPA", raw)[name], value)
        self.assertEqual(raw[0x64], 0x23)
        self.assertEqual(raw[0x61], 0xc8)
        with self.assertRaises(ValueError):
            fleet.set_control("CPA001", "overlay-text", "x"*17)

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_hx_v2_overlay_uses_full_snapshot(self, devices, factory):
        from unittest.mock import PropertyMock
        device = factory.return_value.__enter__.return_value
        device.serial, device.desc = b"CLD001", fleet.MODELS["CLD"].encode()
        devices.return_value = [(b"Decimator", device.desc, device.serial)]
        raw = bytearray(b"GW" + bytes(510))
        cls = fleet.decimctl.protocol.CPA_HX_V2_Registers
        type(device).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))
        type(device).raw_registers = PropertyMock(side_effect=lambda: bytes(raw))
        device.fpga_write_bytes.side_effect = lambda addr, data: raw.__setitem__(slice(addr, addr+len(data)), data)
        self.assertTrue(fleet.set_control("CLD001", "overlay-text", "HX")["changed"])
        self.assertEqual(raw[0xc0:0xc2], b"HX")

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_tally_target_writes_by_revision(self, devices, factory):
        from unittest.mock import PropertyMock
        device = factory.return_value.__enter__.return_value
        cls = fleet.decimctl.protocol.VFA_Registers
        raw = bytearray(b"GW" + bytes(510))
        type(device).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))
        type(device).raw_registers = PropertyMock(side_effect=lambda: bytes(raw))
        device.fpga_write_bytes.side_effect = lambda addr, data: raw.__setitem__(slice(addr, addr+len(data)), data)
        for prefix, (address, mask, choices) in fleet.TALLY_FIELDS.items():
            device.serial = (prefix + "001").encode()
            device.desc = fleet.MODELS[prefix].encode()
            devices.return_value = [(b"Decimator", device.desc, device.serial)]
            for label, code in choices.items():
                raw[address] = 0xa0 | (mask ^ code)
                result = fleet.set_control(device.serial.decode(), "tally-target", label)
                self.assertTrue(result["changed"])
                self.assertEqual(raw[address], 0xa0 | code)
                self.assertEqual(fleet.decode_controls(prefix, raw)["tally-target"], label)
        with self.assertRaisesRegex(ValueError, "unsupported tally"):
            fleet.set_control("OBA001", "tally-target", "tally-boxes")

    def test_window_flip_revision_and_bits(self):
        self.assertEqual(fleet.window_field("MQD", "window-4-flip-horizontal", "on"),
                         (0x0a, 8, 8))
        self.assertEqual(fleet.window_field("MQD", "window-4-flip-vertical", "off"),
                         (0x0c, 8, 0))
        raw = bytearray(512)
        raw[0x0c] = 8
        self.assertEqual(fleet.decode_controls("MQD", raw)["window-4-flip-vertical"], "on")
        for prefix, window in (("MQD", 5), ("VPA", 1)):
            with self.assertRaises(ValueError):
                fleet.window_field(prefix, f"window-{window}-flip-horizontal", "on")

    def test_graticule_enable_banks(self):
        raw = bytearray(512)
        for window, aspect, address, bit in (
            (1, "anamorphic", 0x69, 1),
            (8, "letterbox", 0x6b, 0x80),
            (9, "pillarbox", 0x6e, 1),
            (16, "anamorphic", 0x6a, 0x80),
        ):
            name = f"window-{window}-graticule-{aspect}"
            self.assertEqual(fleet.window_field("VPA", name, "on"), (address, bit, bit))
            raw[address] |= bit
            self.assertEqual(fleet.decode_controls("VPA", raw)[name], "on")
            self.assertEqual(fleet.window_field("VPA", name, "off"), (address, bit, 0))
        with self.assertRaises(ValueError):
            fleet.window_field("MQD", "window-5-graticule-anamorphic", "on")
        with self.assertRaises(ValueError):
            fleet.window_field("VPA", "window-1-graticule-anamorphic", "invalid")

    def test_graticule_geometry_order_and_encoding(self):
        raw = bytearray(512)
        for window in (1, 8, 9, 16):
            for offset, field in enumerate(fleet.GRATICULE_GEOMETRY):
                name = f"window-{window}-{field}"
                address = 0x80 + 8*(window-1) + offset
                self.assertEqual(fleet.window_field("VPA", name, "16.5"), (address, 255, 33))
                raw[address] = 33
                self.assertEqual(fleet.decode_controls("VPA", raw)[name], "16.5")
        for value in ("-1", "100.5", "12.25", "nan"):
            with self.assertRaises(ValueError):
                fleet.window_field("VPA", "window-1-graticule-1-x-start", value)
        with self.assertRaises(ValueError):
            fleet.window_field("MQD", "window-5-graticule-1-x-start", "5")

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_graticule_all_preserves_inactive_rows(self, devices, factory):
        from unittest.mock import PropertyMock
        device = factory.return_value.__enter__.return_value
        device.serial, device.desc = b"VFA001", fleet.MODELS["VFA"].encode()
        devices.return_value = [(b"Decimator", device.desc, device.serial)]
        raw = bytearray(b"GW" + bytes(510))
        raw[0x6b:0x6d] = bytes((0x80, 0x40))
        cls = fleet.decimctl.protocol.VFA_Registers
        type(device).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))
        device.fpga_write_bytes.side_effect = lambda addr, data: raw.__setitem__(slice(addr, addr+len(data)), data)
        fleet.set_control("VFA001", "graticule-all-letterbox", "on")
        self.assertEqual(raw[0x6b:0x6d], bytes((0xbf, 0x40)))
        self.assertEqual(fleet.decode_controls("VFA", raw)["graticule-all-letterbox"], "on")
        fleet.set_control("VFA001", "graticule-all-letterbox", "off")
        self.assertEqual(raw[0x6b:0x6d], bytes((0x80, 0x40)))

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_graticule_geometry_write_checks_partner(self, devices, factory):
        from unittest.mock import PropertyMock
        device = factory.return_value.__enter__.return_value
        device.serial, device.desc = b"VPA001", fleet.MODELS["VPA"].encode()
        devices.return_value = [(b"Decimator", device.desc, device.serial)]
        raw = bytearray(b"GW" + bytes(510))
        raw[0x80:0x84] = bytes((10, 20, 190, 180))
        cls = fleet.decimctl.protocol.VFA_Registers
        type(device).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))
        device.fpga_write_bytes.side_effect = lambda addr, data: raw.__setitem__(addr, data[0])
        fleet.set_control("VPA001", "window-1-graticule-1-x-start", "20.5")
        self.assertEqual(raw[0x80], 41)
        with self.assertRaisesRegex(ValueError, "at least 10"):
            fleet.set_control("VPA001", "window-1-graticule-1-x-end", "30")
        self.assertEqual(raw[0x82], 190)

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_dmon_4s_hdmi_shared_fields(self, devices, factory):
        from unittest.mock import PropertyMock
        device = factory.return_value.__enter__.return_value
        device.serial, device.desc = b"MDB001", b"DMON-4S"
        devices.return_value = [(b"Decimator", device.desc, device.serial)]
        raw = bytearray(b"GW" + bytes(510))
        raw[0x23] = 0xc0
        raw[0x24] = 0x80
        cls = fleet.decimctl.protocol.VFA_Registers
        type(device).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))
        device.fpga_write_bytes.side_effect = lambda addr, data: raw.__setitem__(addr, data[0])
        for name, value, address, byte in (
            ("multiview-format", "720p30", 0x32, 18),
            ("multiview-format", "720p29.97", 0x32, 19),
            ("multiview-format", "1080p60", 0x32, 25),
            ("hdmi-4-type", "ycbcr422-8ch", 0x23, 0xf0),
            ("hdmi-4-source", "multiview", 0x23, 0xf4),
            ("loop-1-to-2", "on", 0x24, 0x81),
            ("loop-3-to-4", "on", 0x24, 0x83),
            ("loop-1-to-2", "off", 0x24, 0x82),
        ):
            fleet.set_control("MDB001", name, value)
            self.assertEqual(raw[address], byte)
            self.assertEqual(fleet.decode_controls("MDB", raw)[name], value)
        for serial, name, value in (("MQD001", "hdmi-4-type", "dvi"),
                                    ("OBA001", "hdmi-type", "dvi")):
            with self.assertRaises(ValueError):
                fleet.set_control(serial, name, value)

    @patch.object(fleet.decimctl, "Device")
    @patch.object(fleet.decimctl, "list_devices")
    def test_mqc_test_pattern_keeps_enable_bit(self, devices, factory):
        from unittest.mock import PropertyMock
        device = factory.return_value.__enter__.return_value
        device.serial, device.desc = b"MQC001", fleet.MODELS["MQC"].encode()
        devices.return_value = [(b"Decimator", device.desc, device.serial)]
        raw = bytearray(b"GW" + bytes(510))
        raw[0x0e] = 0x80
        cls = fleet.decimctl.protocol.VFA_Registers
        type(device).registers = PropertyMock(side_effect=lambda: cls.from_buffer_copy(raw))
        device.fpga_write_bytes.side_effect = lambda addr, data: raw.__setitem__(addr, data[0])
        for name, value, address, expected in (
            ("test-pattern-enable", "on", 0x0e, 0x81),
            ("test-pattern", "54", 0x0e, 0xeb),
            ("test-pattern-enable", "off", 0x0e, 0xea),
            ("test-audio", "split", 0x0f, 3),
            ("vfa-output-3g-b", "on", 0x58, 1),
        ):
            fleet.set_control("MQC001", name, value)
            self.assertEqual(raw[address], expected)
            self.assertEqual(fleet.decode_controls("MQC", raw)[name], value)
        with self.assertRaises(ValueError):
            fleet.set_control("MQC001", "test-pattern", "55")
        with self.assertRaises(ValueError):
            fleet.set_control("MQD001", "test-pattern-enable", "on")


    def test_multiview_format_revision_map(self):
        from decimator_net.variants import multiview_formats
        full = dict(multiview_formats("MQD"))
        compact = dict(multiview_formats("MDB"))
        self.assertEqual(full[5], "1080psf30")
        self.assertEqual(full[23], "1080p60")
        self.assertEqual(len(compact), 21)
        self.assertNotIn("1080psf30", compact.values())
        self.assertEqual(compact[27], "1080p50")

    def test_unpacked_meter_pair_options(self):
        self.assertEqual(fleet.window_field("VFA", "window-6-meter-right", "4"),
                         (0x75, 0xf0, 0x40))
        for prefix, value in (("VFA", "5"), ("VPA", "3"), ("MPA", "0")):
            with self.assertRaises(ValueError):
                fleet.window_field(prefix, "window-1-meter-left", value)
