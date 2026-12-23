import threading
import time
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from decimator_net.live_control import LiveControlError, change_live, live_rows


def baseline(prefix):
    raw = bytearray(b"GW" + bytes(510))
    raw[3], raw[5] = 1, 2
    if prefix in fleet.VFA:
        raw[0x7c] = 0xa6
        raw[0x38] = 0x10
        for index in range(fleet.VFA[prefix][0]):
            raw[0x80+8*index:0x88+8*index] = fleet.VFA_GRATICULE_PRESETS["anamorphic"]
    else:
        raw[0x31] = 0xa0
        raw[0x61] = 0x18
    return raw


class Fake(FixtureBackend):
    """Synthetic transport with injected read/write failures; no USB."""
    def __init__(self, serial, raw, effect=None):
        super().__init__(serial, raw)
        self.effect = effect
        self.open_count = 0
        self.is_open = False
        self.max_open = 0

    def __enter__(self):
        assert not self.is_open
        self.is_open = True
        self.open_count += 1
        return self

    def __exit__(self, *args):
        self.is_open = False
        return False

    def fpga_write_bytes(self, address, data):
        if not self.is_open:
            raise AssertionError("attempted write outside serial-bound owner")
        if self.effect and not self.writes:
            return self.effect(self, address, data)
        return super().fpga_write_bytes(address, data)


class LiveControlTests(unittest.TestCase):
    def call(self, b, field, previous, new, version="1.2"):
        return change_live(b.serial.decode(), field, previous, new, version, backend=b)

    def assert_rejected(self, b, field, previous, new, version="1.2"):
        raw = bytes(b.raw)
        with self.assertRaises(LiveControlError) as error:
            self.call(b, field, previous, new, version)
        self.assertEqual(bytes(b.raw), raw)
        self.assertFalse(b.writes)
        return str(error.exception)

    def test_priority_model_roundtrips(self):
        for p, field, start, end, address, expected in (
                ("MQD", "meter-combination", "bar-and-float", "bar", 0x7c, b"\xa2"),
                ("MQC", "window-1-source", "1", "3", 0x38, b"\x12"),
                ("KPA", "sdi-output", "sdi", "scaler", 0x31, b"\xa2"),
                ("CLD", "sdi-output", "sdi", "hdmi", 0x31, b"\xa1"),
                ("LXA", "lx-output-mode", "auto", "cross", 0x37, b"\x01")):
            with self.subTest(p=p, field=field):
                raw = baseline(p)
                b = Fake(p+"001", raw)
                result = self.call(b, field, start, end)
                self.assertEqual(result["readback"], end)
                self.assertEqual(result["restore_status"], "operator_restore_pending")
                self.assertEqual(b.writes, [(address, expected)])
                self.assertEqual(self.call(b, field, end, start)["readback"], start)
                self.assertEqual(bytes(b.raw), bytes(raw))
                unchanged = self.call(b, field, start, start)
                self.assertEqual(unchanged["restore_status"], "not_needed")
                self.assertEqual(len(b.writes), 2)

    def test_single_text_buffer_and_nonrestorable_text(self):
        raw = baseline("MQD")
        raw[0x100:0x110] = b"CAM 1".ljust(16, b"\0")
        b = Fake("MQD001", raw)
        self.call(b, "window-1-text", "CAM 1", "WIDE")
        self.assertEqual(b.writes, [(0x100, b"WIDE".ljust(16,b"\0"))])
        self.call(b, "window-1-text", "WIDE", "CAM 1")
        self.assertEqual(bytes(b.raw), bytes(raw))
        raw[0x100:0x110] = b"CAM 1\0JUNK".ljust(16,b"\0")
        self.assert_rejected(Fake("MQD001", raw), "window-1-text", "CAM 1", "WIDE")

    def test_guards_before_write(self):
        for field, start, value, expected in (
            ("auto-save", "off", "on", "persistence"),
            ("window-5-source", "1", "2", "unmapped"),
            ("graticule-all-preset", "anamorphic", "letterbox", "preset"),
            ("window-1-graticule-anamorphic", "off", "on", "unresolved"),
            ("layout-slot", "1", "2", "unmapped"),
            ("firmware-version", "1.2", "2.0", "read-only"),
            ("window-1-source", "1", "5", "unsupported"),
            ("window-1-source", "2", "3", "stale"),
        ):
            with self.subTest(field=field):
                self.assertIn(expected,self.assert_rejected(Fake("MQD001", baseline("MQD")),field,start,value))
        self.assertIn("version", self.assert_rejected(Fake("MQD001", baseline("MQD")),
                      "window-1-source", "1", "2", "2.2"))
        raw = baseline("MQD")
        raw[0x5e] |= 1
        self.assertIn("Auto Save",self.assert_rejected(Fake("MQD001", raw),"window-1-source","1","2"))
        self.assertIn("aliased",self.assert_rejected(Fake("OBA001",baseline("OBA")),"tally-target","border-or-tally-boxes","outside-safe-action"))
        self.assertIn("pinned driver",self.assert_rejected(Fake("CLE001",baseline("CLE")),"sdi-output","sdi","hdmi"))

    def test_legacy_hx_hardware_menu_conflicts_are_blocked(self):
        b = Fake("CLD001", baseline("CLD"))
        self.assertIn("legacy MD-HX", self.assert_rejected(
            b, "output-image-aspect", "0", "4"))
        self.assertIn("unsupported candidate", self.assert_rejected(
            b, "converter-format", "0", "56"))
        self.assertIn("legacy MD-HX", self.assert_rejected(
            b, "sdi-input-6g-colour", "709", "2020"))
        rows = live_rows("CLD001",baseline("CLD"),"1.2")
        row = next(r for r in rows if r["field"]=="converter-format")
        self.assertTrue(row["live_testable"])
        self.assertEqual(len(row["options"]),41)

    def test_identity_and_layout_guards(self):
        b = Fake("MQD001", baseline("MQD"))
        original = b.list_devices
        b.list_devices = lambda: original()*2
        self.assertIn("exactly one",self.assert_rejected(b,"window-1-source","1","2"))
        b = Fake("MQD001", baseline("MQD"))
        b.desc=b"12G-CROSS"
        self.assertIn("model/serial",self.assert_rejected(b,"window-1-source","1","2"))
        b = Fake("MQD001", baseline("MQD"))
        b.layout = fleet.decimctl.protocol.CPA_Registers
        self.assertIn("layout",self.assert_rejected(b,"window-1-source","1","2"))
        b = Fake("MQD001", baseline("MQD"))
        b.raw[:2] = b"NO"
        self.assertIn("signature",self.assert_rejected(b,"window-1-source","1","2"))

    def test_rollback_when_device_normalizes_target(self):
        def normalized(b, address, data):
            # Requested SDI 2; fake firmware normalizes to SDI 3. Adjacent nibble intact.
            FixtureBackend.fpga_write_bytes(b, address, b"\x12")
        raw = baseline("MQD")
        b = Fake("MQD001", raw, normalized)
        with self.assertRaises(LiveControlError) as error:
            self.call(b,"window-1-source","1","2")
        report=error.exception.report
        self.assertEqual(report["readback"],"3")
        self.assertEqual(report["restore_status"],"restored")
        self.assertTrue(report["rollback_attempted"])
        self.assertFalse(report["changed"])
        self.assertEqual(b.writes,[(0x38,b"\x12"),(0x38,b"\x10")])
        self.assertEqual(bytes(b.raw),bytes(raw))

    def test_adjacent_bit_mismatch_does_not_restore_over_foreign_changes(self):
        def adjacent(b, address, data):
            FixtureBackend.fpga_write_bytes(b,address,b"\x21")
        b=Fake("MQD001",baseline("MQD"),adjacent)
        with self.assertRaisesRegex(LiveControlError,"readback mismatch") as error:
            self.call(b,"window-1-source","1","2")
        self.assertEqual(error.exception.report["restore_status"],"failed_or_unsafe")
        self.assertFalse(error.exception.report["rollback_attempted"])
        self.assertEqual(b.writes,[(0x38,b"\x21")])
        self.assertEqual(b.raw[0x38],0x21)

    def test_failed_write_after_mutation_restores_once(self):
        def interrupted(b,address,data):
            FixtureBackend.fpga_write_bytes(b,address,data)
            raise OSError("interrupted write")
        raw = baseline("MQD")
        b=Fake("MQD001",raw,interrupted)
        with self.assertRaises(LiveControlError) as error:
            self.call(b,"window-1-source","1","2")
        self.assertEqual(error.exception.report["restore_status"],"restored")
        self.assertEqual(b.writes,[(0x38,b"\x11"),(0x38,b"\x10")])
        self.assertEqual(bytes(b.raw),bytes(raw))

    def test_identity_failure_after_mutation_never_writes_rollback(self):
        def disconnected(b,address,data):
            FixtureBackend.fpga_write_bytes(b,address,data)
            b.raw[:2]=b"NO"
        b=Fake("MQD001",baseline("MQD"),disconnected)
        with self.assertRaises(LiveControlError) as error:
            self.call(b,"window-1-source","1","2")
        self.assertEqual(error.exception.report["restore_status"],"unverified_readback")
        self.assertIsNone(error.exception.report["changed"])
        self.assertEqual(len(b.writes),1)

    def test_failed_rollback_reports_actual_status_no_retry(self):
        class FailedRollback(Fake):
            def fpga_write_bytes(self,address,data):
                if self.writes:
                    self.writes.append((address,bytes(data)))
                    return
                FixtureBackend.fpga_write_bytes(self,address,b"\x12")
        b=FailedRollback("MQD001",baseline("MQD"))
        with self.assertRaises(LiveControlError) as error:
            self.call(b,"window-1-source","1","2")
        self.assertEqual(error.exception.report["restore_status"],"failed_verification")
        self.assertEqual(len(b.writes),2)
        self.assertEqual(b.raw[0x38],0x12)

    def test_serialized_concurrent_compare_and_set(self):
        def delayed(b,address,data):
            time.sleep(0.03)
            FixtureBackend.fpga_write_bytes(b,address,data)
        b=Fake("MQD001",baseline("MQD"),delayed)
        results=[]
        start=threading.Barrier(3)
        def worker(value):
            start.wait()
            try:
                results.append(self.call(b,"window-1-source","1",value))
            except LiveControlError as error:
                results.append(str(error))
        threads=[threading.Thread(target=worker,args=(value,)) for value in ("2","3")]
        for t in threads:t.start()
        start.wait()
        for t in threads:t.join()
        self.assertEqual(len([r for r in results if isinstance(r,dict)]),1)
        self.assertIn("stale",next(r for r in results if isinstance(r,str)))
        self.assertEqual(len(b.writes),1)

    def test_all_advertised_controls_can_roundtrip_on_current_synthetic_baseline(self):
        checked = 0
        for prefix in fleet.MODELS:
            raw = baseline(prefix)
            serial = prefix + "001"
            for row in live_rows(serial, raw, "1.2"):
                if not row["live_testable"]:
                    continue
                field, previous = row["field"], row["value"]
                alternatives = (["UCP TEST" if previous != "UCP TEST" else "UCP ALT"]
                    if row["type"] == "text" else [
                    option["value"] for option in row["options"] if option["value"] != previous])
                probes = alternatives if len(alternatives) <= 4 else [
                    alternatives[0], alternatives[-1], alternatives[len(alternatives)//2]]
                b = Fake(serial, raw)
                for target in probes:
                    try:
                        self.call(b, field, previous, target)
                    except LiveControlError:
                        self.assertFalse(b.writes, (prefix, field, target))
                        continue
                    self.assertEqual(len(b.writes), 1, (prefix, field, target))
                    self.call(b, field, target, previous)
                    self.assertEqual(len(b.writes), 2, (prefix, field, target))
                    self.assertEqual(bytes(b.raw), bytes(raw), (prefix, field, target))
                    checked += 1
                    break
                else:
                    self.fail(f"advertised field cannot complete a roundtrip: {prefix} {field}")
        self.assertGreater(checked, 2000)
        print(f"Mapped live candidate fake-transport exact roundtrips: {checked}")

    def test_rows_respect_all_30_prefixes_and_auto_save(self):
        for prefix in fleet.MODELS:
            rows=live_rows(prefix+"001",baseline(prefix),"1.2")
            active=[r for r in rows if r["editable"]]
            mapped=prefix.encode() in fleet.decimctl._SERIAL_PREFIX_TO_TYPE
            self.assertEqual(bool(active),mapped,prefix)
            for row in active:
                self.assertTrue(row["live_testable"])
                self.assertFalse(row["fixture_testable"])
                self.assertEqual(row["evidence"],"mapped-candidate")
                self.assertIsNone(row["live_block_reason"])
                self.assertNotIn(row["field"],("auto-save","multiview"))
            if prefix in fleet.AUTO_SAVE_REGISTERS:
                raw=baseline(prefix); raw[fleet.AUTO_SAVE_REGISTERS[prefix]]|=1
                self.assertFalse(any(r["editable"] for r in live_rows(prefix+"001",raw,"1.2")))

if __name__=="__main__":
    unittest.main()
