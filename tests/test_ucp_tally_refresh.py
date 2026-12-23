import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.ucp_fixture import control_rows
from tools.ucp_tally_refresh_trace import build

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path("/private/tmp/ucp-dmg-executable")
EVIDENCE = ROOT / "docs/evidence/ucp306-tally-refresh-v1.json"


class TallyRefreshTests(unittest.TestCase):
    def test_recorded_projection_and_feedback(self):
        trace = json.loads(EVIDENCE.read_text())
        self.assertEqual(trace["refresh_mask"], 1)
        self.assertEqual([c["stock_selection"] for c in trace["cases"]], [0, 1, 0, 1])
        for prefix in fleet.VFA:
            labels, _ = fleet.tally_targets(prefix)
            for code in range(4):
                raw = bytearray(b"GW" + bytes(510))
                raw[0x57] = 0xa0 | code
                rows = {row["field"]: row for row in control_rows(prefix, raw)}
                if not labels:
                    self.assertNotIn("tally-target-stock-selection", rows)
                    continue
                projection = rows["tally-target-stock-selection"]
                self.assertEqual(projection["value"], labels[code & 1])
                self.assertFalse(projection["editable"])
                self.assertEqual(rows["tally-target-raw"]["value"], f"0x{0xa0 | code:02x}")
                self.assertFalse(rows["tally-target-raw"]["editable"])
                self.assertEqual(raw[0x57], 0xa0 | code)
        raw = bytearray(b"GW" + bytes(510))
        raw[0x57] = 2
        rows = {row["field"]: row for row in control_rows("VFA", raw)}
        self.assertEqual(rows["tally-target"]["value"], "tally-boxes")
        self.assertEqual(rows["tally-target-stock-selection"]["value"], "Border")

    @unittest.skipUnless(BINARY.exists(), "requires pinned local UCP executable")
    def test_reproduce_native_refresh(self):
        self.assertEqual(build(BINARY.read_bytes()), json.loads(EVIDENCE.read_text()))
