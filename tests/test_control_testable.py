import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from decimator_net.ucp_fixture import testable_controls


class ControlTestableTests(unittest.TestCase):
    def test_geometry_probe_tries_a_valid_alternate(self):
        raw = bytearray(b"GW" + bytes(510))
        raw[0x80:0x84] = bytes((10, 10, 60, 60))
        rows = {row["field"]: row for row in testable_controls("MQD001", raw)}
        end = rows["window-1-graticule-1-x-end"]
        self.assertTrue(end["fixture_testable"], end)
        self.assertEqual(end["probe_value"], "100")

    def test_probe_is_offline_and_restores_exactly(self):
        raw = bytearray(b"GW" + bytes(510))
        raw[0x7c] = 0xa6
        original = bytes(raw)
        rows = {row["field"]: row for row in testable_controls("MQD001", raw)}
        self.assertTrue(rows["tally-target"]["fixture_testable"])
        self.assertTrue(rows["meter-combination"]["fixture_testable"])
        self.assertFalse(rows.get("auto-save", {}).get("fixture_testable", False))
        self.assertEqual(bytes(raw), original)
        self.assertFalse(any(row["fixture_testable"] for row in testable_controls("OBA001", original)
                             if row["field"] == "tally-target"))

    def test_cli_requires_fixture_and_never_changes_it(self):
        def run(*args):
            return subprocess.run([sys.executable, "-m", "decimator_net.cli", *args],
                                  capture_output=True, text=True)
        self.assertNotEqual(run("--control-testable", "MQD001").returncode, 0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "image.bin"
            raw = b"GW" + bytes(510)
            path.write_bytes(raw)
            result = run("--control-testable", "MQD001", "--fleet-fixture", str(path))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(json.loads(result.stdout)["hardware_verified"])
            self.assertEqual(path.read_bytes(), raw)
