import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.ucp_kpa_format_trace import Image
from tools.ucp_vfa_hdmi_output_trace import OUTPUT, generate

ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / "UCP 3.0.6 ARM.app/Contents/MacOS/ucp"


class HdmiOutputTests(unittest.TestCase):
    def test_native_trace_and_catalog_gates(self):
        trace = json.loads(OUTPUT.read_text())
        self.assertEqual(trace["type_label_parts"], ["HDMI Output ", " Type"])
        catalog = json.loads((ROOT / "src/decimator_net/ucp_catalog.json").read_text())["models"]
        for prefix in ("MDA", "MDB"):
            self.assertNotIn("hdmi-type", catalog[prefix])
            for i in range(1, 5):
                self.assertEqual(catalog[prefix][f"hdmi-{i}-type"]["label"], f"HDMI Output {i} Type")
                self.assertEqual(len(catalog[prefix][f"hdmi-{i}-source"]["options"]), 5)
        for prefix in ("OAA", "OBA"):
            self.assertNotIn("hdmi-type", catalog[prefix])
        for prefix in ("MQD", "VFA"):
            self.assertIn("hdmi-type", catalog[prefix])
            self.assertNotIn("hdmi-1-type", catalog[prefix])

    @unittest.skipUnless(EXE.exists(), "pinned UCP executable unavailable")
    def test_pinned_native_ranges_and_literals(self):
        self.assertEqual(generate(Image(EXE.read_bytes())), json.loads(OUTPUT.read_text()))

    def test_control_test_entry_point(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.bin"
            original = b"GW" + bytes([0xc0]) * 510
            path.write_bytes(original)
            proc = subprocess.run([sys.executable, "-m", "decimator_net.cli", "--control-testable",
                                   "MDA001", "--fleet-fixture", str(path)],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            rows = {row["field"]: row for row in json.loads(proc.stdout)["controls"]}
            for i in range(1, 5):
                for kind in ("type", "source"):
                    self.assertTrue(rows[f"hdmi-{i}-{kind}"]["fixture_testable"])
            self.assertNotIn("hdmi-type", rows)
            self.assertEqual(path.read_bytes(), original)
