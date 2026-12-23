import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tools.verify_decimctl_pr_series import PATCH_DIR, verify


class DecimctlSeriesTests(unittest.TestCase):
    def test_series_patch_digests_and_order(self):
        manifest = json.loads((PATCH_DIR / "decimctl-upstream-series-v1.json").read_text())
        self.assertEqual([entry["file"] for entry in manifest["series"]], [
            "decimctl-upstream-prerequisite-v1.patch",
            "decimctl-model-controls.patch",
            "decimctl-firmware-display.patch",
        ])
        for entry in manifest["series"]:
            self.assertEqual(hashlib.sha256((PATCH_DIR / entry["file"]).read_bytes()).hexdigest(),
                             entry["sha256"])

    def test_changed_upstream_blob_is_rejected(self):
        manifest = json.loads((PATCH_DIR / "decimctl-upstream-series-v1.json").read_text())
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / manifest["files"][0]["path"]
            first.parent.mkdir(parents=True, exist_ok=True)
            first.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "Upstream blob or mode differs"):
                verify(Path(directory))
