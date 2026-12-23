import hashlib
import json
from pathlib import Path
import unittest

from tools.ucp_native_slice import extract

ROOT = Path(__file__).resolve().parents[1]
EXECUTABLE = ROOT / "UCP 3.0.6 ARM.app/Contents/MacOS/ucp"


class NativeSliceTests(unittest.TestCase):
    @unittest.skipUnless(EXECUTABLE.exists(), "requires the local official UCP executable")
    def test_hdmi_input_type_trace_matches_executable(self):
        trace = json.loads((ROOT / "docs/evidence/ucp306-kpa-hdmi-input-type-trace.json").read_text())
        data = EXECUTABLE.read_bytes()
        for name, region in trace["ranges"].items():
            with self.subTest(name=name):
                code = extract(data, int(region["address"], 16), region["length"])
                self.assertEqual(hashlib.sha256(code).hexdigest(), region["sha256"])

    @unittest.skipUnless(EXECUTABLE.exists(), "requires the local official UCP executable")
    def test_custom_name_trace_matches_executable(self):
        trace = json.loads((ROOT / "docs/evidence/ucp306-custom-name-trace.json").read_text())
        data = EXECUTABLE.read_bytes()
        for name, region in trace["ranges"].items():
            with self.subTest(name=name):
                code = extract(data, int(region["address"], 16), region["length"])
                self.assertEqual(hashlib.sha256(code).hexdigest(), region["sha256"])

    @unittest.skipUnless(EXECUTABLE.exists(), "requires the local official UCP executable")
    def test_genlock_source_visibility_trace_matches_executable(self):
        trace = json.loads((ROOT / "docs/evidence/ucp306-kpa-genlock-source-trace.json").read_text())
        data = EXECUTABLE.read_bytes()
        for name, region in trace["ranges"].items():
            with self.subTest(name=name):
                code = extract(data, int(region["address"], 16), region["length"])
                self.assertEqual(hashlib.sha256(code).hexdigest(), region["sha256"])

    @unittest.skipUnless(EXECUTABLE.exists(), "requires the local official UCP executable")
    def test_gpi_trace_ranges_match_pinned_executable(self):
        trace = json.loads((ROOT / "docs/evidence/ucp306-vfa-gpi-trace.json").read_text())
        data = EXECUTABLE.read_bytes()
        for name, region in trace["ranges"].items():
            with self.subTest(name=name):
                code = extract(data, int(region["address"], 16), region["length"])
                self.assertEqual(hashlib.sha256(code).hexdigest(), region["sha256"])

    @unittest.skipUnless(EXECUTABLE.exists(), "requires the local official UCP executable")
    def test_tally_handler_matches_pinned_trace(self):
        trace = json.loads((ROOT / "docs/evidence/ucp306-tally-write-trace.json").read_text())
        data = EXECUTABLE.read_bytes()
        code = extract(data, int(trace["routine"], 16), trace["code_length"])
        self.assertEqual(hashlib.sha256(code).hexdigest(), trace["code_sha256"])
        with self.assertRaises(ValueError):
            extract(data[:-1], int(trace["routine"], 16), 4)
