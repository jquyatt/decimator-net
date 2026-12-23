import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.ucp_fixture import FixtureSession, control_rows


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/evidence/ucp306-test-patterns-v1.json"
EXECUTABLE = ROOT / "UCP 3.0.6 ARM.app/Contents/MacOS/ucp"


class TestPatternTests(unittest.TestCase):
    def test_converter_audio_labels_and_masked_fixture_restore(self):
        panels = json.loads((ROOT / "docs/evidence/ucp306-test-audio-v1.json").read_text())["panels"]
        for prefix, panel in (("KPA", "KPA"), ("CLD", "KPA"), ("CPA", "CPA")):
            for field, offset in (("sdi-test-audio", 0x82), ("hdmi-test-audio", 0x83)):
                with self.subTest(prefix=prefix, field=field):
                    raw = bytearray(b"GW" + bytes(510))
                    raw[offset] = 0xfc
                    session = FixtureSession({prefix + "001": raw})
                    row = next(r for r in control_rows(prefix, raw) if r["field"] == field)
                    self.assertEqual([o["label"] for o in row["options"]],
                                     [i["label"] for i in panels[panel][field]["items"]])
                    for value in ("1", "2", "3", "0"):
                        session.change(prefix + "001", field, value)
                        self.assertEqual(session.images[prefix + "001"][offset], 0xfc | int(value))
                        self.assertEqual(fleet.decode_controls(prefix, session.images[prefix + "001"])[field], value)
                    self.assertEqual(session.images[prefix + "001"], raw)
                    with self.assertRaises(ValueError):
                        session.change(prefix + "001", field, "4")

    def test_multiview_audio_labels_and_restore(self):
        panels = json.loads((ROOT / "docs/evidence/ucp306-test-audio-v1.json").read_text())["panels"]
        raw = bytearray(b"GW" + bytes(510))
        raw[0x0f] = 0xfc
        session = FixtureSession({"MQC001": raw})
        row = next(r for r in control_rows("MQC", raw) if r["field"] == "test-audio")
        self.assertEqual([o["label"] for o in row["options"]],
                         [i["label"] for i in panels["VFA"]["test-audio"]["items"]])
        for value, code in (("tone", 1), ("mixed", 2), ("split", 3), ("off", 0)):
            session.change("MQC001", "test-audio", value)
            self.assertEqual(session.images["MQC001"][0x0f], 0xfc | code)
        self.assertEqual(session.images["MQC001"], raw)

    def test_native_counts_labels_and_reversible_fixture_edits(self):
        panels = json.loads(EVIDENCE.read_text())["panels"]
        for prefix, panel, field, offset, mask, last in (
                ("KPA", "KPA", "converter-test-pattern", 0x81, 0x3f, "57"),
                ("CPA", "CPA", "converter-test-pattern", 0x81, 0x3f, "53"),
                ("MQC", "VFA", "test-pattern", 0x0e, 0x7e, "54")):
            with self.subTest(prefix=prefix):
                raw = bytearray(b"GW" + bytes(510))
                raw[offset] = 0x81 if panel == "VFA" else 0xc0
                session = FixtureSession({prefix + "001": raw})
                row = next(r for r in control_rows(prefix, raw) if r["field"] == field)
                self.assertEqual([o["label"] for o in row["options"]],
                                 [i["label"] for i in panels[panel]["items"]])
                self.assertEqual(row["options"][-1]["value"], last)
                session.change(prefix + "001", field, last)
                changed = session.images[prefix + "001"]
                self.assertEqual((changed[offset] ^ raw[offset]) & ~mask, 0)
                self.assertEqual(fleet.decode_controls(prefix, changed)[field], last)
                session.change(prefix + "001", field, row["value"])
                self.assertEqual(session.images[prefix + "001"], raw)
                with self.assertRaises(ValueError):
                    session.change(prefix + "001", field, str(int(last) + 1))
                invalid = bytearray(raw)
                invalid[offset] = (invalid[offset] & ~mask) | (
                    (54 << 1) if panel == "VFA" else int(last) + 1)
                invalid_row = next(r for r in control_rows(prefix, invalid) if r["field"] == field)
                self.assertFalse(invalid_row["editable"])

    @unittest.skipUnless(EXECUTABLE.exists(), "pinned UCP executable is unavailable")
    def test_native_constructor_evidence(self):
        from tools.ucp_test_pattern_trace import build
        self.assertEqual(build(EXECUTABLE), json.loads(EVIDENCE.read_text()))
        from tools.ucp_test_audio_trace import build as audio
        self.assertEqual(audio(EXECUTABLE),
                         json.loads((ROOT / "docs/evidence/ucp306-test-audio-v1.json").read_text()))
        from tools.ucp_layout_selector_trace import build as layout_selectors
        self.assertEqual(layout_selectors(EXECUTABLE), json.loads(
            (ROOT / "docs/evidence/ucp306-layout-selectors-unlabeled-v1.json").read_text()))
