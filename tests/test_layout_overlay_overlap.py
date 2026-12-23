import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import unittest

from decimator_net.layout import encode_layout_fields, overlay_overlap_flags
from decimator_net.ucp_fixture import FixtureSession, change_layout
from tools.ucp_layout_overlay_overlap_check import check

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path("/private/tmp/ucp-dmg-executable")


class OverlayOverlapTests(unittest.TestCase):
    def test_inclusive_edges_and_per_overlay_flags(self):
        for x, expected in ((127, [[True, True]]), (128, [[False, False]])):
            payload = encode_layout_fields(bytes(128), 4, {0: {
                "window-1c": 0, "window-20": 0, "window-24": 0,
                "window-28": x, "window-2c": 0, "window-30": 0,
            }})
            self.assertEqual(overlay_overlap_flags(payload, 4), expected)

    def test_fixture_feedback_updates_and_cannot_be_written(self):
        payload = encode_layout_fields(bytes(128), 4, {0: {
            "window-1c": 0, "window-20": 0, "window-24": 0,
            "window-28": 128, "window-2c": 0, "window-30": 0,
        }})
        session = FixtureSession({"MQD001": b"GW" + bytes(510)}, {"MQD001": payload})
        field = "layout-window-1-overlay-1-overlap"
        def row():
            return next(r for r in session.status()["devices"][0]["configuration"]["ucp_controls"]
                        if r["field"] == field)
        self.assertEqual(row()["value"], "clear")
        self.assertFalse(row()["editable"])
        with self.assertRaises(ValueError):
            session.change("MQD001", field, "1")
        with self.assertRaises(ValueError):
            change_layout("MQD001", payload, field, "1")
        self.assertEqual(session.layouts["MQD001"], payload)

    def test_cli_inspection(self):
        payload = bytes(128)
        result = subprocess.run([sys.executable, str(ROOT / "tools/ucp_layout_edit.py"),
                                 str(ROOT / "tests/fixtures/synthetic-layout-4windows.bin"),
                                 "--capacity", "4", "--geometry", "--check-overlay-overlap"],
                                capture_output=True, text=True, check=True)
        flags = json.loads(result.stdout)["overlay_overlap_flags"]
        self.assertEqual(len(flags), 4)
        self.assertTrue(all(len(pair) == 2 for pair in flags))
        self.assertEqual(overlay_overlap_flags(payload, 4), [[True, True]])

    @unittest.skipUnless(BINARY.exists() and platform.system() == "Darwin"
                         and platform.machine() == "arm64" and shutil.which("xcrun"),
                         "requires pinned UCP and Apple Silicon toolchain")
    def test_native_comparison(self):
        evidence = ROOT / "docs/evidence/ucp306-layout-overlay-overlap-check-v1.json"
        self.assertEqual(check(BINARY), json.loads(evidence.read_text()))
