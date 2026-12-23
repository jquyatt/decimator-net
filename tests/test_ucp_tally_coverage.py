import json
from pathlib import Path
import subprocess
import sys
import unittest

from decimator_net import fleet
from tools.ucp_tally_coverage import build

ROOT = Path(__file__).resolve().parents[1]


class TallyCoverageTests(unittest.TestCase):
    def test_mapping_and_aliases(self):
        table = build()["models"]
        self.assertEqual(set(table), set(fleet.MODELS))
        self.assertEqual(table["OBA"]["status"], "ambiguous")
        self.assertFalse(table["OBA"]["offline_editable"])
        self.assertEqual([o["code"] for o in table["OBA"]["options"]], [0, 1, 0])
        self.assertEqual([o["code"] for o in table["MQD"]["options"]], [0, 1])
        self.assertEqual([o["code"] for o in table["VFA"]["options"]], [0, 1, 2])
        for prefix, model in table.items():
            self.assertEqual(model["offline_editable"], prefix in fleet.TALLY_FIELDS)
            for option in model["options"]:
                self.assertEqual(option["stock_refresh_index"], option["code"] & 1)
                self.assertEqual(option["stock_refresh_label"],
                                 model["options"][option["code"] & 1]["label"])
                self.assertEqual(option["stock_refresh_matches"],
                                 option["index"] == (option["code"] & 1))
            if model["offline_editable"]:
                address, mask, choices = fleet.TALLY_FIELDS[prefix]
                self.assertEqual((model["address"], model["mask"]), (address, mask))
                self.assertEqual({o["label"].lower().replace(" ", "-"): o["code"]
                                  for o in model["options"]}, choices)

    def test_generated_table_is_current(self):
        subprocess.run([sys.executable, str(ROOT / "tools/ucp_tally_coverage.py"), "--check"], check=True)
        self.assertEqual(json.loads((ROOT / "docs/evidence/ucp306-tally-targets-v1.json").read_text()), build())
