import itertools
import json
from pathlib import Path
import unittest

from tools.ucp_tally_menu_native import FLAGS, OUTPUT, build, evaluate

BINARY = Path("/private/tmp/ucp-dmg-executable")


class TallyMenuNativeTests(unittest.TestCase):
    def test_all_recorded_gate_cases(self):
        report = json.loads(OUTPUT.read_text())
        self.assertEqual(report["flag_offsets"], list(FLAGS))
        self.assertEqual(len(report["cases"]), 128)
        for case in report["cases"]:
            flags = dict(zip(FLAGS, case["flags"]))
            first_gate = any(flags[k] for k in (0x54, 0x55, 0x53, 0x57))
            second_gate = any(flags[k] for k in (0x54, 0x55, 0x4f, 0x50, 0x51))
            expected = ("hidden" if not first_gate or not second_gate else
                        "short" if flags[0x54] or flags[0x55] else "full")
            self.assertEqual(case["menu"], expected)

    @unittest.skipUnless(BINARY.exists(), "requires pinned local UCP executable")
    def test_reproduce_native_gate_evidence(self):
        self.assertEqual(build(BINARY.read_bytes()), json.loads(OUTPUT.read_text()))

    def test_invalid_flags_rejected(self):
        with self.assertRaises(ValueError):
            evaluate(b"", [2] * 7)
