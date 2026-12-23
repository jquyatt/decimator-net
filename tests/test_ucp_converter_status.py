import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from decimator_net import cli, fleet
from decimator_net.fixture import FixtureBackend
from decimator_net.ucp_fixture import FixtureSession, control_rows
from tools.ucp_converter_status_trace import (
    CPA_ENTRY, CPA_END, compare_cpa, evidence, generate,
)
from tools.ucp_kpa_format_trace import Image, load_instructions, trace

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path("/private/tmp/ucp-dmg-executable")


class ConverterStatusTests(unittest.TestCase):
    def test_status_entry_points_use_native_legacy_format(self):
        raw = bytearray(b"GW" + bytes(510))
        raw[0x10:0x14] = bytes.fromhex("02 10 20 1c")
        device = FixtureBackend("CLD001", raw)
        result = fleet.status(device.registers, "CLD")
        self.assertEqual(result["inputs"][0], {"locked": True, "display": "SD 720x576i50"})
        with patch.object(cli.decimctl, "Device") as factory, \
             patch.object(cli.decimctl, "status_snapshot", return_value={"inputs": {"1": "Unknown"}}), \
             patch.object(cli, "hx_configuration", return_value={}):
            factory.return_value.__enter__.return_value = device
            result = cli.read_device("CLD001", "MD-HX")
        self.assertEqual(result["inputs"]["sdi"]["format"], "SD 720x576i50")
        self.assertEqual(result["inputs"]["sdi"]["raw"]["wire_bytes"], "0210")

    def test_legacy_and_cpa_status_gates_and_readonly_feedback(self):
        raw = bytearray(b"GW" + bytes(510))
        raw[0x10:0x14] = bytes.fromhex("02 10 20 1c")
        for prefix in fleet.CPA_STATUS | fleet.KPA_LEGACY:
            rows = {row["field"]: row for row in control_rows(prefix, raw)}
            expected = ("SD 720x576i50", "3G-A 1920x1080p60") if prefix in fleet.KPA_LEGACY else (
                "Unlocked", "SD 720x576i50")
            for field, value in zip(("sdi-input-status", "hdmi-input-status"), expected):
                self.assertEqual(rows[field]["value"], value, prefix)
                self.assertFalse(rows[field]["editable"])
            session = FixtureSession({prefix + "001": raw})
            with self.assertRaises(ValueError):
                session.change(prefix + "001", "sdi-input-status", "Unlocked")
            self.assertEqual(session.images[prefix + "001"], bytes(raw))

    def test_table_digest_and_ignored_bits(self):
        report = json.loads((ROOT / "docs/evidence/ucp306-converter-status-v1.json").read_text())
        table = ROOT / "src/decimator_net/kpa_legacy_formats.json"
        self.assertEqual(hashlib.sha256(table.read_bytes()).hexdigest(), report["legacy_table_sha256"])
        for low in range(256):
            for high in range(32):
                self.assertEqual(fleet.kpa_legacy_format(low, high),
                                 fleet.kpa_legacy_format(low, high | 0xe0))

    @unittest.skipUnless(BINARY.exists(), "requires pinned UCP executable and otool")
    def test_reproduce_native_mapping(self):
        image = Image(BINARY.read_bytes())
        code = load_instructions(BINARY)
        table = generate(image, code)
        self.assertEqual(table, fleet._kpa_legacy_formats())
        for low in range(0, 256, 17):
            for high in (0x90, 0x9c, 0xff):
                self.assertEqual(trace(image, code, low, high, legacy=True)[0].strip(),
                                 fleet.kpa_legacy_format(low, high))
        comparison = compare_cpa(image, load_instructions(BINARY, CPA_ENTRY, CPA_END))
        report = json.loads((ROOT / "docs/evidence/ucp306-converter-status-v1.json").read_text())
        self.assertEqual(evidence(image, table, comparison), report)
