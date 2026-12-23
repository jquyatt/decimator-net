import ctypes.util
import os
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from decimator_net.layout import (decode_geometry, encode_geometry, layout_offset,
                                  decode_tally_fields, encode_tally_fields, tally_fields,
                                  decode_layout_fields, encode_layout_fields, layout_fields, window_overlaps)
from tools.ucp_pcap import bulk_pairs, decode, extract_layout_record, samples

ROOT = Path(__file__).resolve().parents[1]
CAPTURE = os.environ.get("DECIMATOR_PRIVATE_PCAP")


class LayoutTests(unittest.TestCase):
    def test_synthetic_layout_fixture_digest_and_geometry(self):
        raw = (ROOT / "tests/fixtures/synthetic-layout-4windows.bin").read_bytes()
        self.assertEqual(len(raw), 512)
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "649ee2bc1486d21f47bdfefe93a12feadbfc19ec572ee6a45085c71db3b1b0c0")
        self.assertEqual(decode_geometry(raw), [dict(x=x, y=y, width=960, height=540)
                                               for y in (0, 540) for x in (0, 960)])

    def test_window_overlap_matches_inclusive_native_bounds(self):
        fixture = ROOT / "tests/fixtures/synthetic-layout-4windows.bin"
        raw = fixture.read_bytes()
        self.assertEqual(window_overlaps(raw), [])
        windows = decode_geometry(raw)
        windows[1]["x"] -= 1
        edited = encode_geometry(raw, windows)
        self.assertEqual(window_overlaps(edited), [[1, 2]])
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools/ucp_layout_edit.py"), str(fixture),
             "--capacity", "4", "--geometry", "--check-overlap"],
            capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), {"windows": decode_geometry(raw), "overlap_pairs": []})
        cli = subprocess.run(
            [sys.executable, "-m", "decimator_net.cli", "--layout-inspect", str(fixture),
             "--layout-capacity", "4"], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(cli.stdout),
                         {"backend": "offline-layout", "windows": decode_geometry(raw),
                          "window_overlap_pairs": [], "overlay_overlap_checked": False})
        invalid = subprocess.run(
            [sys.executable, "-m", "decimator_net.cli", "--layout-inspect", str(fixture)],
            capture_output=True, text=True)
        self.assertNotEqual(invalid.returncode, 0)

    def test_geometry_cli_edit_and_exact_restore(self):
        tool = ROOT / "tools/ucp_layout_edit.py"
        fixture = ROOT / "tests/fixtures/synthetic-layout-4windows.bin"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = decode_geometry(fixture.read_bytes())
            changed = [dict(window) for window in original]
            changed[0]["width"] -= 1
            changes = root / "changes.json"
            edited, restored = root / "edited.bin", root / "restored.bin"

            def run(source, output):
                return subprocess.run([sys.executable, str(tool), str(source), "--capacity", "4",
                                       "--geometry", "--changes", str(changes), "--output", str(output)],
                                      capture_output=True, text=True)

            changes.write_text(json.dumps(changed))
            result = run(fixture, edited)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), changed)
            self.assertEqual(edited.read_bytes()[6:128], fixture.read_bytes()[6:128])
            changes.write_text(json.dumps(original))
            self.assertEqual(run(edited, restored).returncode, 0)
            self.assertEqual(restored.read_bytes(), fixture.read_bytes())
            self.assertNotEqual(run(edited, restored).returncode, 0)

    def test_synthetic_layout_fixture(self):
        payload = (ROOT / "tests/fixtures/synthetic-layout-4windows.bin").read_bytes()
        self.assertEqual(len(payload), 512)
        self.assertEqual(hashlib.sha256(payload).hexdigest(),
                         "649ee2bc1486d21f47bdfefe93a12feadbfc19ec572ee6a45085c71db3b1b0c0")
        self.assertEqual(decode_geometry(payload), [dict(x=x, y=y, width=960, height=540)
                                                   for y in (0, 540) for x in (0, 960)])

    def test_all_serialized_fields_round_trip(self):
        for capacity in (4, 6, 9, 12, 16):
            fields = layout_fields(capacity)
            self.assertGreater(len(fields), 60)
            used = 0
            for bit, width in fields.values():
                mask = ((1 << width)-1) << bit
                self.assertFalse(used & mask)
                used |= mask
            payload = bytes(range(256))
            decoded = decode_layout_fields(payload, capacity)
            self.assertEqual(encode_layout_fields(payload, capacity, dict(enumerate(decoded))), payload)
            for name, (bit, width) in tally_fields(capacity).items():
                source = {"tally-x-offset": "window-34", "tally-y-offset": "window-38",
                          "tally-size-code": "window-3c"}[name]
                self.assertEqual(fields[source], (bit, width))
            with self.assertRaises(ValueError):
                encode_layout_fields(payload, capacity, {0: {"window-left": 2048}})

    def test_tally_fields_preserve_other_bits(self):
        for capacity, start in ((4, 0x1f3), (6, 0x220), (9, 0x220), (12, 0x220), (16, 0x220)):
            original = bytes([0xa5])*256
            changes = {1: {"tally-x-offset": 321, "tally-y-offset": 123, "tally-size-code": 7}}
            edited = encode_tally_fields(original, capacity, changes)
            self.assertEqual(decode_tally_fields(edited, capacity)[1], changes[1])
            self.assertEqual(edited[:128], original[:128])
            mask = ((1 << 28)-1) << start
            before = int.from_bytes(original[128:], "little")
            after = int.from_bytes(edited[128:], "little")
            self.assertEqual(before & ~mask, after & ~mask)
            self.assertEqual(tally_fields(capacity)["tally-size-code"], (start+22, 6))
        with self.assertRaises(ValueError):
            encode_tally_fields(bytes(128), 4, {0: {"tally-size-code": 64}})
        with self.assertRaises(ValueError):
            encode_tally_fields(bytes(128), 4, {1: {"tally-x-offset": 1}})

    def test_record_bounds_and_preservation(self):
        original = bytes([255])*512
        boxes = [dict(x=x, y=y, width=960, height=540)
                 for y in (0, 540) for x in (0, 960)]
        encoded = encode_geometry(original, boxes)
        self.assertEqual(decode_geometry(encoded), boxes)
        self.assertEqual(encoded[:6], bytes.fromhex('00 f8 1d 00 36 f4'))
        for start in range(0,512,128):
            self.assertEqual(encoded[start+5] & 240, 240)
            self.assertEqual(encoded[start+6:start+128], bytes([255])*122)
        boxes[0]['width'] = 0
        with self.assertRaises(ValueError):
            encode_geometry(original, boxes)

    def test_layout_addresses(self):
        self.assertEqual(layout_offset(3,4,1),0x24200)
        self.assertEqual(layout_offset(0,16,0),0x1e0000)
        self.assertEqual(layout_offset(3,16,31)+16*128,0x220000)
        with self.assertRaises(ValueError):
            layout_offset(0,0,0)

    @unittest.skipUnless(CAPTURE and Path(CAPTURE).is_file() and ctypes.util.find_library("lz4"),
                         "opt-in: DECIMATOR_PRIVATE_PCAP and liblz4 required")
    def test_private_capture_decoder(self):
        # Private capture is not bundled or sought automatically. Restrict this
        # opt-in test to an authorized local DMON capture of the four-window read.
        source = Path(CAPTURE).read_bytes()
        events = decode(source)
        records = [event for event in events if event.get("address") == "a24200"
                   and event.get("opcode") == "0x3"]
        self.assertTrue(records)
        record = extract_layout_record(source, 0xa24200)
        self.assertEqual(len(record["payload"]), 512)
        self.assertEqual(decode_geometry(record["payload"]),
                         [dict(x=x, y=y, width=960, height=540)
                          for y in (0, 540) for x in (0, 960)])
        with self.assertRaises(ValueError):
            decode(source[:-1])
