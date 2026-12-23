import itertools
import json
from pathlib import Path
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from decimator_net.variants import tally_targets
from tools.ucp_tally_native import report

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/evidence/ucp306-tally-native-branch-v1.json"
BINARY = Path("/private/tmp/ucp-dmg-executable")


class NativeTallyTests(unittest.TestCase):
    def test_recorded_branch_and_masks(self):
        data = json.loads(EVIDENCE.read_text())
        self.assertEqual(data["code_sha256"],
                         "d30c5795b12daeac1dd3de8bfc5087eb4518eec12a27ec58b344d24b786ff997")
        cases = {(tuple(c["flags"]), c["index"]): c["staged_byte"] for c in data["cases"]}
        self.assertEqual(len(cases), 32)
        for flags in itertools.product((0, 1), repeat=3):
            for index in range(4):
                self.assertEqual(cases[flags, index], index & (1 if any(flags) else 3))

    @unittest.skipUnless(BINARY.exists(), "requires pinned local UCP executable")
    def test_reproduce_native_branch(self):
        self.assertEqual(report(BINARY.read_bytes()), json.loads(EVIDENCE.read_text()))

    def test_all_editable_targets_preserve_and_restore_full_image(self):
        for prefix in fleet.VFA:
            labels, mask = tally_targets(prefix)
            if not labels or prefix == "OBA":
                self.assertNotIn(prefix, fleet.TALLY_FIELDS)
                continue
            serial = prefix + "001"
            for baseline in range(len(labels)):
                raw = bytearray(b"GW" + bytes(510))
                raw[0x57] = 0xa0 | baseline
                original = bytes(raw)
                backend = FixtureBackend(serial, original)
                for index, label in enumerate(labels):
                    value = label.lower().replace(" ", "-")
                    fleet.set_control(serial, "tally-target", value, backend=backend)
                    self.assertEqual(backend.raw[0x57], 0xa0 | index)
                    self.assertEqual(fleet.decode_controls(prefix, backend.raw)["tally-target"], value)
                    self.assertEqual(bytes(backend.raw[:0x57]), original[:0x57])
                    self.assertEqual(bytes(backend.raw[0x58:]), original[0x58:])
                baseline_value = labels[baseline].lower().replace(" ", "-")
                fleet.set_control(serial, "tally-target", baseline_value, backend=backend)
                self.assertEqual(bytes(backend.raw), original)

    def test_oba_alias_cannot_be_written(self):
        raw = bytearray(b"GW" + bytes(510))
        backend = FixtureBackend("OBA001", raw)
        self.assertEqual(fleet.decode_controls("OBA", raw)["tally-target"], "border-or-tally-boxes")
        for value in ("border", "outside-safe-action", "tally-boxes"):
            with self.assertRaises(ValueError):
                fleet.set_control("OBA001", "tally-target", value, backend=backend)
        self.assertEqual(bytes(backend.raw), bytes(raw))
