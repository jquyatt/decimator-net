import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from tools.ucp_kpa_format_trace import Image
from tools.ucp_vfa_meter_buffer_trace import OUTPUT, branch_target, generate

BINARY = Path("/private/tmp/ucp-dmg-executable")


class MeterBufferTests(unittest.TestCase):
    def test_branch_decoder(self):
        self.assertEqual(branch_target(0x1006c98f0, 0x97ff1576), 0x10068eec8)
        with self.assertRaises(ValueError):
            branch_target(0, 0)

    @unittest.skipUnless(BINARY.exists(), "requires pinned local UCP executable")
    def test_native_buffer_extent(self):
        evidence = generate(Image(BINARY.read_bytes()))
        self.assertEqual(evidence, json.loads(OUTPUT.read_text()))
        self.assertEqual(evidence["packed"]["window_counts"], [4, 16])

    def test_buffer_change_and_restore_all_meter_models(self):
        for prefix in fleet.VFA_AUDIO_METERS:
            with self.subTest(prefix=prefix):
                count = fleet.VFA[prefix][0]
                length = count // 2 if count in (4, 16) else count
                raw = bytearray(b"GW" + bytes(510))
                raw[0x70:0x70+length] = bytes([0x11]) * length
                baseline = bytes(raw)
                backend = FixtureBackend(prefix + "001", baseline)
                field = "meter-pairs-right-all"
                address, shift, maximum = fleet.meter_pair_field(prefix, count-1, "right")
                original = (raw[address] >> shift) & (3 if maximum == 2 else 15)
                value = "2"
                expected = bytearray(raw[0x70:0x70+length])
                mask = (3 if maximum == 2 else 15) << shift
                for index in range(count):
                    offset, shift, maximum = fleet.meter_pair_field(prefix, index, "right")
                    mask = (3 if maximum == 2 else 15) << shift
                    expected[offset-0x70] = (expected[offset-0x70] & ~mask) | (2 << shift)
                fleet.set_control(prefix + "001", field, value, backend=backend)
                self.assertEqual(backend.writes, [(0x70, bytes(expected))])
                self.assertEqual(fleet.decode_controls(prefix, backend.raw)[field], value)
                fleet.set_control(prefix + "001", field, str(original), backend=backend)
                self.assertEqual(bytes(backend.raw), baseline)

    def test_individual_write_is_one_byte_and_bulk_rejects_mixed_baselines(self):
        from decimator_net.ucp_fixture import control_rows
        for prefix in fleet.VFA_AUDIO_METERS:
            count = fleet.VFA[prefix][0]
            raw = bytearray(b"GW" + bytes(510))
            backend = FixtureBackend(prefix + "001", raw)
            field = f"window-{count}-meter-left"
            offset, shift, maximum = fleet.meter_pair_field(prefix, count - 1, "left")
            fleet.set_control(prefix + "001", field, "1", backend=backend)
            self.assertEqual(backend.writes, [(offset, bytes([1 << shift]))])
            self.assertEqual(fleet.decode_controls(prefix, backend.raw)["meter-pairs-left-all"], "mixed")
            rows = {r["field"]: r for r in control_rows(prefix, backend.raw)}
            self.assertFalse(rows["meter-pairs-left-all"]["editable"])
            with self.assertRaisesRegex(ValueError, "mixed or unmapped"):
                fleet.set_control(prefix + "001", "meter-pairs-left-all", "2", backend=backend)
            self.assertEqual(len(backend.writes), 1)
            fleet.set_control(prefix + "001", field, "0", backend=backend)
            self.assertEqual(bytes(backend.raw), raw)

    def test_session_bulk_change_and_restore(self):
        from decimator_net.ucp_fixture import FixtureSession
        for prefix in fleet.VFA_AUDIO_METERS:
            serial = prefix + "001"
            raw = bytes(b"GW" + bytes(510))
            session = FixtureSession({serial: raw})
            field = "meter-pairs-right-all"
            self.assertEqual(session.change(serial, field, "2")["value"], "2")
            decoded = fleet.decode_controls(prefix, session.images[serial])
            self.assertEqual(decoded[field], "2")
            self.assertEqual(decoded["meter-pairs-left-all"], "0")
            session.change(serial, field, "0")
            self.assertEqual(session.images[serial], raw)

    def test_readback_checks_unchanged_buffer_bytes(self):
        class CorruptingFixture(FixtureBackend):
            def fpga_write_bytes(self, address, data):
                super().fpga_write_bytes(address, data)
                self.raw[0x70] ^= 1

        backend = CorruptingFixture("VPA001", b"GW" + bytes(510))
        with self.assertRaisesRegex(RuntimeError, "meter buffer readback mismatch"):
            fleet.set_control("VPA001", "meter-pairs-right-all", "2", backend=backend)
