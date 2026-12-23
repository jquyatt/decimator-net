import json
from pathlib import Path
import shutil
import unittest

from decimator_net.fleet import kpa_native_format
from tools.ucp_kpa_format_trace import Image, generate, load_instructions, trace

ROOT = Path(__file__).resolve().parents[1]
EXECUTABLE = ROOT / "UCP 3.0.6 ARM.app/Contents/MacOS/ucp"
TABLE = ROOT / "src/decimator_net/kpa_formats.json"


class KpaFormatTests(unittest.TestCase):
    def test_native_branch_examples(self):
        cases = [
            (0, 0x00, ("Unlocked ", 0)),
            (0, 0x40, ("SD 720x480i59.94", 0)),
            (1, 0x40, ("SD 720x576i50", 3)),
            (0, 0x50, ("ED 720x480p59.94", 0)),
            (4, 0x60, ("HD 1920x1080i60", 7)),
            (0x20, 0x68, ("3G-A 1920x1080p60", 7)),
            (0x20, 0x6a, ("3G-B 1920x1080p60", 7)),
            (0x21, 0x6c, ("3G-A 1920x1080p59.94", 7)),
            (0x20, 0x70, ("6G 3840x2160p30", 9)),
            (0x20, 0x78, ("12G 3840x2160p60", 9)),
            (0, 0x58, ("640x350p85.08", 11)),
            (4, 0x48, ("Unlocked ", 0)),
        ]
        for low, status, expected in cases:
            self.assertEqual(kpa_native_format(low, status), expected)
            self.assertEqual(kpa_native_format(low, status | 0x80), expected)

    @unittest.skipUnless(EXECUTABLE.exists() and shutil.which("otool"), "needs local pinned UCP and otool")
    def test_reproduce_entire_table_from_native_helper(self):
        image = Image(EXECUTABLE.read_bytes())
        code = load_instructions(EXECUTABLE)
        result = generate(image, code)
        self.assertEqual(json.loads(json.dumps(result)), json.loads(TABLE.read_text()))
        for low, status in ((4, 0x60), (0x20, 0x6a), (0x21, 0x6c), (0x20, 0x78)):
            text, locked, aspect = trace(image, code, low, status)
            self.assertEqual(locked, 1)
            self.assertEqual(kpa_native_format(low, status), (text, aspect))
