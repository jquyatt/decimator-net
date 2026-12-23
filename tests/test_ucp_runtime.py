"""Local binary integration checks. The executable isn't distributed with the package."""
import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "UCP 3.0.6 ARM.app/Contents/MacOS/ucp"


@unittest.skipUnless(APP.exists() and shutil.which("otool"), "needs local UCP ARM and otool")
class RuntimeTests(unittest.TestCase):
    def test_rebuild(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "preview.html"
            subprocess.run([sys.executable, str(ROOT / "tools/ucp_form.py"),
                            str(APP), str(output)], check=True)
            data = json.JSONDecoder().raw_decode(output.read_text().split("const data=", 1)[1])[0]
        self.assertEqual(len(data["nodes"]), 55)
        controls = data["controls"]
        self.assertEqual(len(controls), 616)
        self.assertEqual(len({(c["family"], c["tab"]) for c in controls}), 34)
        self.assertFalse(any(c["tab"] == "Unassigned" for c in controls))
        with (ROOT / "docs/evidence/ucp306-writes.csv").open() as source:
            indexed = {str(int(a, 16) - 2**32): [r, n] for a, r, n in list(csv.reader(source))[1:]}
        self.assertEqual(data["writes"], indexed)
        self.assertEqual(len(data["variants"]), 30)
        self.assertEqual(data["variants"]["CLD"]["family"], "KPA")
        self.assertEqual(data["variants"]["CLC"]["family"], "CPA")
        self.assertEqual(data["variants"]["MQD"]["args"], [4, 2, 0])
        self.assertEqual(data["variants"]["VLB"]["args"], [12, 0, 1])
        def labels(prefix):
            return {row["text"] for row in controls if row["pc"] in data["variants"][prefix]["sites"]}
        self.assertNotIn("Use Genlock as Reference", labels("CLD"))
        self.assertIn("Use Genlock as Reference", labels("KPA"))
        self.assertIn("Output", labels("LXA"))
        self.assertNotIn("Output", labels("CLA"))
        self.assertNotIn("Horizontal Flip Enable", labels("LXA"))
        self.assertEqual(len(data["expressions"]), 17)
        for pc, operands in indexed.items():
            expressions = data["expressions"].get(pc, [None, None])
            for immediate, expression in zip(operands, expressions):
                self.assertNotEqual(bool(immediate), bool(expression))
        expected = {"3G-SDI Output Format": "0x2c", "Horizontal Flip Enable": "0x2d",
                    "Vertical Flip Enable": "0x2d", "Use Genlock as Reference": "0x33",
                    "SDI Output Source": "0x31", "HDMI Output Source": "0x32"}
        for label, addr in expected.items():
            i = next(i for i, c in enumerate(controls)
                     if c["family"] == "KPA" and c["text"] == label)
            field = controls[i + 1]
            self.assertEqual([indexed[str(call)] for call in field["calls"]], [[addr, "0x1"]])
            if label == "3G-SDI Output Format":
                self.assertEqual(field["options"], ["A", "B"])
