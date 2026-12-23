import json
from pathlib import Path
import shutil
import unittest

from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from decimator_net.ucp_fixture import control_rows
from tools.ucp_converter_menus import build

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/evidence/ucp306-converter-menus-v1.json"
BINARY = Path("/private/tmp/ucp-dmg-executable")


class ConverterMenuTests(unittest.TestCase):
    def test_stock_labels_and_encoded_changes(self):
        menus = json.loads(EVIDENCE.read_text())["menus"]
        self.assertEqual([i["label"] for i in menus["sd-input-aspect"]["items"]],
                         ["4:3", "14:9", "16:9"])
        self.assertEqual(menus["converter-format"]["items"][0]["label"], "SD 720x480i59.94")
        self.assertEqual(menus["converter-format"]["items"][56]["label"], "12G 4096x2160p50")
        self.assertEqual(menus["input-image-aspect"]["items"][0]["label"], "Input")
        self.assertEqual(menus["input-image-aspect"]["items"][27]["label"], "72:35 (2.057)")
        self.assertEqual(menus["output-image-aspect"]["items"][4]["label"], "Stretch")
        self.assertEqual(menus["cpa-converter-format"]["items"][25]["label"], "3G 1920x1080p60")
        for prefix in fleet.CPA_SCALERS:
            serial = prefix + "001"
            for name in ("converter-format", "sd-to-sd-aspect", "sd-to-hd-aspect",
                         "hd-to-sd-aspect", "hd-to-hd-aspect"):
                menu = menus["cpa-" + name]
                original = b"GW" + bytes([0xa0]) * 510
                # Establish a valid baseline for the field being tested.
                _, address, mask, choices = fleet.fields_for(prefix)[name]
                raw = bytearray(original)
                raw[address] &= ~mask
                original = bytes(raw)
                backend = FixtureBackend(serial, original)
                row = next(r for r in control_rows(prefix, original) if r["field"] == name)
                self.assertEqual([i["label"] for i in row["options"]],
                                 [i["label"] for i in menu["items"]])
                for item in menu["items"]:
                    value = item["value"]
                    fleet.set_control(serial, name, value, backend=backend)
                    self.assertEqual(backend.raw[address], (original[address] & ~mask) | choices[value])
                    self.assertEqual(fleet.decode_controls(prefix, backend.raw)[name], value)
                fleet.set_control(serial, name, "0", backend=backend)
                self.assertEqual(bytes(backend.raw), original)
        for prefix in fleet.KPA_FAMILY:
            serial = prefix + "001"
            for name, menu in menus.items():
                if name.startswith("cpa-"):
                    continue
                raw = bytearray(b"GW" + bytes(510))
                raw[0x23], raw[0x24], raw[0x25] = 0xa0, 0xc0, 0x80
                original = bytes(raw)
                backend = FixtureBackend(serial, original)
                row = next(r for r in control_rows(prefix, original) if r["field"] == name)
                self.assertEqual(row["options"], [{"value": i["value"], "label": i["label"]}
                                                  for i in menu["items"]])
                _, address, mask, choices = fleet.fields_for(prefix)[name]
                for item in menu["items"]:
                    value = item["value"]
                    fleet.set_control(serial, name, value, backend=backend)
                    self.assertEqual(backend.raw[address], (original[address] & ~mask) | choices[value])
                    self.assertEqual(fleet.decode_controls(prefix, backend.raw)[name], value)
                    self.assertEqual(bytes(backend.raw[:address]), original[:address])
                    self.assertEqual(bytes(backend.raw[address+1:]), original[address+1:])
                fleet.set_control(serial, name, fleet.decode_controls(prefix, original)[name], backend=backend)
                self.assertEqual(bytes(backend.raw), original)

    @unittest.skipUnless(BINARY.exists() and shutil.which("xcrun"), "requires pinned UCP and llvm-objdump")
    def test_recover_native_constructor_menus(self):
        self.assertEqual(build(BINARY), json.loads(EVIDENCE.read_text()))
