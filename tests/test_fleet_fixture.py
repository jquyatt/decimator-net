import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend


class FixtureCliTests(unittest.TestCase):
    def test_meter_raw_feedback_is_read_only_even_for_unmapped_codes(self):
        from decimator_net.ucp_fixture import control_rows
        raw = bytearray(b"GW" + bytes(510))
        raw[0x70] = 0xff
        for prefix, expected in (("MQD", "3"), ("VFA", "15")):
            rows = {r["field"]: r for r in control_rows(prefix, raw)}
            self.assertEqual(rows["window-1-meter-left-raw"]["value"], expected)
            self.assertFalse(rows["window-1-meter-left-raw"]["editable"])
            self.assertIsNone(rows["window-1-meter-left"]["value"])
            self.assertFalse(rows["window-1-meter-left"]["editable"])
            backend = FixtureBackend(prefix + "001", raw)
            with self.assertRaises(ValueError):
                fleet.set_control(prefix + "001", "window-1-meter-left-raw", "1", backend=backend)
            self.assertFalse(backend.writes)
        self.assertNotIn("window-1-meter-left-raw", fleet.decode_controls("MPA", raw))
    def test_converter_overlay_text_exact_buffer_and_gate(self):
        raw = bytearray(b"GW" + bytes([0xa5]) * 510)
        raw[0xc0:0xd0] = b"Camera 1".ljust(16, b"\0")
        baseline = bytes(raw)
        for prefix in fleet.CONVERTER_GRATICULES:
            serial = prefix + "001"
            backend = FixtureBackend(serial, baseline)
            fleet.set_control(serial, "overlay-text", "Camera 2", backend=backend)
            self.assertEqual(backend.writes, [(0xc0, b"Camera 2".ljust(16, b"\0"))])
            self.assertEqual(fleet.decode_controls(prefix, backend.raw)["overlay-text"], "Camera 2")
            fleet.set_control(serial, "overlay-text", "Camera 1", backend=backend)
            self.assertEqual(bytes(backend.raw), baseline)
        backend = FixtureBackend("MDA001", baseline)
        with self.assertRaises(ValueError):
            fleet.set_control("MDA001", "overlay-text", "Camera 2", backend=backend)
        self.assertFalse(backend.writes)
        raw[0xcf] = 1
        backend = FixtureBackend("KPA001", raw)
        with self.assertRaises(ValueError):
            fleet.set_control("KPA001", "overlay-text", "Camera 2", backend=backend)
        self.assertFalse(backend.writes)

    def test_converter_overlay_text_cli_probe(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "baseline.bin"
            raw = bytearray(b"GW" + bytes(510))
            raw[0xc0:0xd0] = b"Camera 1".ljust(16, b"\0")
            image.write_bytes(raw)
            result = subprocess.run(
                [sys.executable, "-m", "decimator_net.cli", "--control-testable", "KPA001",
                 "--fleet-fixture", str(image)], text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = json.loads(result.stdout)["controls"]
            row = next(row for row in rows if row["field"] == "overlay-text")
            self.assertTrue(row["fixture_testable"], row)
            self.assertEqual(image.read_bytes(), raw)
    def test_vfa_hdmi_output_type_source_share_only_their_own_byte(self):
        baseline = b"GW" + bytes([0xc0]) * 510
        for prefix in ("MDA", "MDB"):
            serial = prefix + "001"
            backend = FixtureBackend(serial, baseline)
            self.assertNotIn("hdmi-type", fleet.decode_controls(prefix, backend.raw))
            for index in range(1, 5):
                type_name, source_name = f"hdmi-{index}-type", f"hdmi-{index}-source"
                for type_value in fleet.VFA_HDMI_TYPES:
                    fleet.set_control(serial, type_name, type_value, backend=backend)
                    self.assertEqual(fleet.decode_controls(prefix, backend.raw)[type_name], type_value)
                    self.assertEqual(backend.raw[0x20+index-1] & 0xc7, 0xc0)
                for source in ("1", "2", "3", "4", "multiview"):
                    fleet.set_control(serial, source_name, source, backend=backend)
                    self.assertEqual(fleet.decode_controls(prefix, backend.raw)[source_name], source)
                    self.assertEqual(backend.raw[0x20+index-1] & 0xf8, 0xf0)
                fleet.set_control(serial, type_name, "dvi", backend=backend)
                fleet.set_control(serial, source_name, "1", backend=backend)
            self.assertEqual(bytes(backend.raw), baseline)
            with self.assertRaises(ValueError):
                fleet.set_control(serial, "hdmi-type", "rgb-2ch", backend=backend)
        for prefix in ("MQD", "VFA", "OAA", "OBA"):
            backend = FixtureBackend(prefix + "001", baseline)
            with self.assertRaises(ValueError):
                fleet.set_control(prefix + "001", "hdmi-1-source", "2", backend=backend)
            self.assertEqual(bytes(backend.raw), baseline)

    def test_vfa_colour_demo_and_meter_restore(self):
        raw = bytearray(b"GW" + bytes([0xa0]) * 510)
        raw[0x7c] = 0xa6
        baseline = bytes(raw)
        for prefix in ("MQD", "MQC"):
            backend = FixtureBackend(prefix + "001", baseline)
            for name, value, original, address, expected in (
                ("umd-foreground", "red-25", "none", 0x60, 0xb4),
                ("meter-combination", "bar", "bar-and-float", 0x7c, 0xa2),
            ):
                fleet.set_control(prefix + "001", name, value, backend=backend)
                self.assertEqual(backend.raw[address], expected)
                self.assertEqual(fleet.decode_controls(prefix, backend.raw)[name], value)
                fleet.set_control(prefix + "001", name, original, backend=backend)
                self.assertEqual(bytes(backend.raw), baseline)
        backend = FixtureBackend("MQD001", baseline)
        fleet.set_control("MQD001", "demo-cycle-type", "layouts", backend=backend)
        self.assertEqual(backend.raw[0x5c], 0xa3)
        fleet.set_control("MQD001", "demo-cycle-type", "none", backend=backend)
        self.assertEqual(bytes(backend.raw), baseline)
        invalid = bytearray(baseline)
        invalid[0x5c] |= 4
        backend = FixtureBackend("MQD001", invalid)
        self.assertIsNone(fleet.decode_controls("MQD", invalid)["demo-cycle-type"])
        with self.assertRaises(ValueError):
            fleet.set_control("MQD001", "demo-cycle-type", "layouts", backend=backend)
        self.assertFalse(backend.writes)
        for prefix, name in (("MQC", "demo-cycle-type"), ("MPA", "meter-combination")):
            with self.assertRaises(ValueError):
                fleet.set_control(prefix + "001", name, "none",
                                  backend=FixtureBackend(prefix + "001", baseline))

    def test_umd_justify_preserves_bits_and_respects_visibility(self):
        baseline = b"GW" + bytes([0xa0]) * 510
        for prefix in ("MQD", "MQC", "VPA"):
            backend = FixtureBackend(prefix + "001", baseline)
            fleet.set_control(prefix + "001", "umd-justify", "right", backend=backend)
            self.assertEqual(backend.writes[-1], (0x62, b"\xa2"))
            self.assertEqual(fleet.decode_controls(prefix, backend.raw)["umd-justify"], "right")
            fleet.set_control(prefix + "001", "umd-justify", "centre", backend=backend)
            self.assertEqual(bytes(backend.raw), baseline)
        for prefix in ("MDA", "MDB", "MPA", "MPB"):
            with self.assertRaises(ValueError):
                fleet.set_control(prefix + "001", "umd-justify", "right",
                                  backend=FixtureBackend(prefix + "001", baseline))

    def test_hdmi_range_uses_output_type_register_not_colour_register(self):
        baseline = b"GW" + bytes([0x87]) * 510
        for prefix in ("CLD", "CLE", "CLF", "KPA", "KPB"):
            backend = FixtureBackend(prefix + "001", baseline)
            for name, expected in (("hdmi-rgb-range", 0x97), ("hdmi-ycbcr-range", 0xa7)):
                before = bytes(backend.raw)
                fleet.set_control(prefix + "001", name, "full", backend=backend)
                self.assertEqual(backend.writes[-1], (0x30, bytes([expected])))
                self.assertEqual(backend.raw[0x71], baseline[0x71])
                self.assertEqual(fleet.decode_controls(prefix, backend.raw)[name], "full")
                fleet.set_control(prefix + "001", name, "limited", backend=backend)
                self.assertEqual(bytes(backend.raw), before)
        for prefix in ("CPA", "MDA", "MQD"):
            with self.assertRaises(ValueError):
                fleet.set_control(prefix + "001", "hdmi-rgb-range", "full",
                                  backend=FixtureBackend(prefix + "001", baseline))

    def test_vfa_hdmi_loop_bits_and_model_gate(self):
        baseline = b"GW" + bytes([0xa0]) * 510
        for prefix in ("MDA", "MDB"):
            backend = FixtureBackend(prefix + "001", baseline)
            for name, expected in (("loop-1-to-2", 0xa1), ("loop-3-to-4", 0xa3)):
                fleet.set_control(prefix + "001", name, "on", backend=backend)
                self.assertEqual(backend.raw[0x24], expected)
                self.assertEqual(fleet.decode_controls(prefix, backend.raw)[name], "on")
            fleet.set_control(prefix + "001", "loop-1-to-2", "off", backend=backend)
            self.assertEqual(backend.raw[0x24], 0xa2)
            fleet.set_control(prefix + "001", "loop-3-to-4", "off", backend=backend)
            self.assertEqual(bytes(backend.raw), baseline)
        for prefix in ("MQD", "MQC"):
            backend = FixtureBackend(prefix + "001", baseline)
            with self.assertRaises(ValueError):
                fleet.set_control(prefix + "001", "loop-1-to-2", "on", backend=backend)
            self.assertEqual(bytes(backend.raw), baseline)

    def test_scaler_sd_aspects_are_independent_and_restorable(self):
        baseline = b"GW" + bytes([0xa0]) * 510
        for prefix in ("CLD", "CLE", "CLF", "KPA", "KPB"):
            backend = FixtureBackend(prefix + "001", baseline)
            for name, address, value in (("sd-input-aspect", 0x23, "2"),
                                         ("sd-output-aspect", 0x24, "1")):
                before = bytes(backend.raw)
                fleet.set_control(prefix + "001", name, value, backend=backend)
                expected = bytearray(before)
                expected[address] = 0xa0 | int(value)
                self.assertEqual(backend.raw, expected)
                self.assertEqual(fleet.decode_controls(prefix, backend.raw)[name], value)
            for name in ("sd-input-aspect", "sd-output-aspect"):
                fleet.set_control(prefix + "001", name, "0", backend=backend)
            self.assertEqual(bytes(backend.raw), baseline)
        with self.assertRaises(ValueError):
            fleet.set_control("MQD001", "sd-input-aspect", "2",
                              backend=FixtureBackend("MQD001", baseline))

    def test_scaler_panel_timeout_codes_and_model_gate(self):
        baseline = b"GW" + bytes([0xa0]) * 510
        for prefix in ("CLD", "CLE", "CLF", "KPA", "KPB"):
            backend = FixtureBackend(prefix + "001", baseline)
            for name, address in (("lcd-off-time", 0x35), ("return-to-status-time", 0x36)):
                fleet.set_control(prefix + "001", name, "30s", backend=backend)
                self.assertEqual(backend.raw[address], 0xa2)
                self.assertEqual(fleet.decode_controls(prefix, backend.raw)[name], "30s")
                fleet.set_control(prefix + "001", name, "5s", backend=backend)
                self.assertEqual(bytes(backend.raw), baseline)
                fleet.set_control(prefix + "001", name, "30m", backend=backend)
                self.assertEqual(backend.raw[address], 0xa6)
                fleet.set_control(prefix + "001", name, "5s", backend=backend)
                self.assertEqual(bytes(backend.raw), baseline)

    def test_kpa_family_colour_override_bits_and_vesa_restore(self):
        baseline = bytearray(b"GW" + bytes([0xa5]) * 510)
        baseline[0x21] &= ~0x0c
        for prefix in ("CLD", "CLE", "CLF", "KPA", "KPB"):
            backend = FixtureBackend(prefix + "001", baseline)
            for name in ("sdi-input-3g-colour-use-always", "sdi-input-6g-colour-use-always",
                         "hdmi-input-3g-colour-use-always", "hdmi-input-6g-colour-use-always",
                         "hdmi-input-vesa-colour-use-always", "hdmi-input-vesa-colour"):
                _, address, mask, choices = fleet.fields_for(prefix)[name]
                before = bytes(backend.raw)
                initial = fleet.decode_controls(prefix, before)[name]
                value = next(label for label in choices if label != initial)
                fleet.set_control(prefix + "001", name, value, backend=backend)
                self.assertEqual(backend.raw[address] & ~mask, before[address] & ~mask)
                self.assertEqual(fleet.decode_controls(prefix, backend.raw)[name], value)
                fleet.set_control(prefix + "001", name, initial, backend=backend)
                self.assertEqual(bytes(backend.raw), before)
        with self.assertRaises(ValueError):
            fleet.set_control("CLA001", "hdmi-input-vesa-colour", "709",
                              backend=FixtureBackend("CLA001", baseline))

    def test_stock_vfa_graticule_presets_are_buffered_and_reversible(self):
        baseline = bytearray(b"GW" + bytes([0xa5]) * 510)
        baseline[0x88:0x90] = bytes.fromhex("0a 0a be be 14 14 b4 b4")
        backend = FixtureBackend("MQD001", baseline)
        name = "window-2-graticule-preset"
        for value, expected in (
            ("letterbox", "0a 20 be a7 14 28 b4 a0"),
            ("pillarbox", "20 0a a7 be 28 14 a0 b4"),
            ("anamorphic", "0a 0a be be 14 14 b4 b4"),
        ):
            fleet.set_control("MQD001", name, value, backend=backend)
            self.assertEqual(backend.writes[-1], (0x88, bytes.fromhex(expected)))
            self.assertEqual(fleet.decode_controls("MQD", backend.raw)[name], value)
            self.assertEqual(backend.raw[:0x88], baseline[:0x88])
            self.assertEqual(backend.raw[0x90:], baseline[0x90:])
        self.assertEqual(backend.raw, baseline)
        with self.assertRaisesRegex(ValueError, "exact restore"):
            fleet.set_control("MQD001", "window-1-graticule-preset", "letterbox", backend=backend)
        with self.assertRaises(ValueError):
            fleet.set_control("MQD001", "window-5-graticule-preset", "letterbox", backend=backend)
        self.assertEqual(backend.raw, baseline)

    def test_cli_change_readback_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = b"GW" + bytes([0xa0]) * 510
            source, changed, restored = (root / name for name in ("baseline", "changed", "restored"))
            source.write_bytes(original)

            def run(image, output, value, serial="KPA001"):
                return subprocess.run(
                    [sys.executable, "-m", "decimator_net.cli", "--fleet-set", serial,
                     "scaler-reference", value, "--fleet-fixture", str(image),
                     "--fixture-output", str(output)],
                    text=True, capture_output=True, check=False)

            result = run(source, changed, "sdi")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["backend"], "offline-fixture")
            expected = bytearray(original)
            expected[0x33] = (expected[0x33] & ~6) | 4
            self.assertEqual(changed.read_bytes(), expected)
            self.assertEqual(fleet.decode_controls("KPA", expected)["scaler-reference"], "sdi")
            inspect = subprocess.run(
                [sys.executable, "-m", "decimator_net.cli", "--fixture-inspect", "KPA001", str(changed)],
                text=True, capture_output=True, check=True)
            self.assertEqual(json.loads(inspect.stdout)["controls"]["scaler-reference"], "sdi")
            self.assertEqual(run(changed, restored, "source").returncode, 0)
            self.assertEqual(restored.read_bytes(), original)
            self.assertEqual(source.read_bytes(), original)
            self.assertNotEqual(run(source, changed, "sdi").returncode, 0)
            self.assertEqual(changed.read_bytes(), expected)
            self.assertNotEqual(run(source, root / "bad", "sdi", "OBA001").returncode, 0)
            self.assertFalse((root / "bad").exists())

    def test_live_fleet_write_requires_backend(self):
        with self.assertRaisesRegex(ValueError, "offline fixture"):
            fleet.set_control("KPA001", "scaler-reference", "sdi")

    def test_unknown_baseline_is_not_overwritten(self):
        raw = bytearray(b"GW" + bytes(510))
        raw[0x61] = 0xe0
        backend = FixtureBackend("CLD001", raw)
        with self.assertRaisesRegex(ValueError, "exact restore"):
            fleet.set_control("CLD001", "meter-combination", "bar", backend=backend)
        self.assertEqual(backend.raw, raw)
        self.assertFalse(backend.writes)

    def test_lx_modes_and_kpb_gates(self):
        baseline = b"GW" + bytes([0xf0]) * 510
        for prefix in ("LXA", "LXB", "LXC", "LXD"):
            backend = FixtureBackend(prefix + "001", baseline)
            fleet.set_control(prefix + "001", "lx-output-mode", "sdi-both", backend=backend)
            self.assertEqual(backend.raw[0x37], 0xf2)
            self.assertEqual(fleet.decode_controls(prefix, backend.raw)["lx-output-mode"], "sdi-both")
            fleet.set_control(prefix + "001", "lx-output-mode", "auto", backend=backend)
            self.assertEqual(backend.raw, baseline)
            with self.assertRaises(ValueError):
                fleet.set_control(prefix + "001", "motion-detect", "42", backend=backend)
        backend = FixtureBackend("KPB001", baseline)
        fleet.set_control("KPB001", "genlock", "always", backend=backend)
        self.assertEqual(backend.raw[0x33], 0xf0)
        with self.assertRaises(ValueError):
            fleet.set_control("KPB001", "genlock-source", "ref1", backend=backend)
        with self.assertRaises(ValueError):
            fleet.set_control("KPB001", "auto-save", "on", backend=backend)

    def test_audio_pair_nibbles(self):
        original = b"GW" + bytes([0x55]) * 510
        for prefix in ("CPA", "CPB", "CPC", "CPE", "CLD", "CLE", "CLF", "KPA", "KPB"):
            backend = FixtureBackend(prefix + "001", original)
            for name, address, mask in (("sdi-audio-pair-1", 0x3a, 15),
                                        ("sdi-audio-pair-2", 0x3a, 240),
                                        ("hdmi-audio-pair-4", 0x39, 240)):
                before = bytes(backend.raw)
                fleet.set_control(prefix + "001", name, "off", backend=backend)
                self.assertEqual(backend.raw[address] & ~mask, before[address] & ~mask)
                self.assertEqual(fleet.decode_controls(prefix, backend.raw)[name], "off")
                initial = fleet.decode_controls(prefix, before)[name]
                if initial is not None:
                    fleet.set_control(prefix + "001", name, initial, backend=backend)
                    self.assertEqual(bytes(backend.raw), before)

    def test_12g_colour_fields_preserve_shared_registers(self):
        original = b"GW" + bytes([0xa5]) * 510
        for prefix in ("KPA", "KPB"):
            backend = FixtureBackend(prefix + "001", original)
            for name in ("sdi-input-3g-colour", "sdi-input-6g-colour",
                         "hdmi-output-3g-colour", "tpg-6g-colour", "hdmi-rgb-range"):
                _, address, mask, choices = fleet.fields_for(prefix)[name]
                before = bytes(backend.raw)
                initial = fleet.decode_controls(prefix, before)[name]
                value = next(label for label in choices if label != initial)
                fleet.set_control(prefix + "001", name, value, backend=backend)
                self.assertEqual(backend.raw[address] & ~mask, before[address] & ~mask)
                self.assertEqual(fleet.decode_controls(prefix, backend.raw)[name], value)
                fleet.set_control(prefix + "001", name, initial, backend=backend)
                self.assertEqual(bytes(backend.raw), before)
        with self.assertRaises(ValueError):
            fleet.set_control("CLA001", "sdi-input-3g-colour", "2020",
                              backend=FixtureBackend("CLA001", original))

    def test_bulk_actions_preserve_inactive_bits(self):
        raw = bytearray(b"GW" + bytes(510))
        raw[0x0a:0x0c] = b"\xa0\x80"
        raw[0x69:0x6b] = b"\xb0\x80"
        raw[0x63:0x65] = b"\xc0\x80"
        for name, address in (("flip-all-horizontal", 0x0a),
                              ("graticule-all-anamorphic", 0x69), ("umd-all", 0x63)):
            backend = FixtureBackend("MQD001", raw)
            fleet.set_control("MQD001", name, "on", backend=backend)
            self.assertEqual(backend.raw[address], raw[address] | 15)
            self.assertEqual(fleet.decode_controls("MQD", backend.raw)[name], "on")
            fleet.set_control("MQD001", name, "off", backend=backend)
            self.assertEqual(backend.raw, raw)
        backend = FixtureBackend("VPA001", raw)
        with self.assertRaises(ValueError):
            fleet.set_control("VPA001", "flip-all-horizontal", "on", backend=backend)
