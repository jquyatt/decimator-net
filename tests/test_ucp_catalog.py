import json
from pathlib import Path
import subprocess
import sys
import unittest

from decimator_net import fleet
from decimator_net.ucp_fixture import control_rows, display_catalog

ROOT = Path(__file__).resolve().parents[1]


class CatalogTests(unittest.TestCase):
    def test_generated_catalog_is_current(self):
        subprocess.run([sys.executable, str(ROOT / "tools/build_ucp_catalog.py"), "--check"], check=True)
        self.assertEqual(set(display_catalog()), set(fleet.MODELS))

    def test_all_multiview_menus_respect_capacity(self):
        raw = b"GW" + bytes(510)
        for prefix, (capacity, _, _) in fleet.VFA.items():
            with self.subTest(prefix=prefix):
                rows = {row["field"]: row for row in control_rows(prefix, raw)}
                for field in ("window-count", "multiview-audio"):
                    self.assertEqual([option["value"] for option in rows[field]["options"]],
                                     [str(i) for i in range(1, capacity + 1)])

    def test_catalog_records_pinned_executable(self):
        catalog = json.loads((ROOT / "src/decimator_net/ucp_catalog.json").read_text())
        ledger = json.loads((ROOT / "docs/evidence/ucp306-parity-v1.json").read_text())
        self.assertEqual(catalog["executable_sha256"], ledger["executable_sha256"])
