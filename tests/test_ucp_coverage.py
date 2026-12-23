import json
from pathlib import Path
import sys
import unittest

from decimator_net import fleet
from decimator_net.layout import tally_fields, layout_fields
from decimator_net.variants import dispatch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
try:
    from ucp_coverage import model_instances
finally:
    sys.path.pop(0)


class CoverageTests(unittest.TestCase):
    def test_inventory_references_and_counts(self):
        path = Path(__file__).resolve().parents[1] / "docs/evidence/ucp306-control-inventory.json"
        data = json.loads(path.read_text())
        expected = dispatch()
        self.assertEqual(set(data["models"]), set(expected))
        for prefix, model in data["models"].items():
            self.assertEqual(model["family"], expected[prefix]["family"])
            self.assertEqual(model["args"], expected[prefix]["args"])
            sites = [data["sites"][address] for address in model["sites"]]
            self.assertTrue(all(site["family"] == model["family"] for site in sites))
            interactive = [site for site in sites if site["kind"] != "Label"]
            counts = model["counts"]
            self.assertEqual(counts["construction_sites"], len(sites))
            self.assertEqual(counts["interactive_sites"], len(interactive))
            self.assertEqual(counts["interactive_with_write_evidence"],
                             sum(bool(site["writes"]) for site in interactive))
            self.assertEqual(counts["interactive_without_write_evidence"],
                             sum(not site["writes"] for site in interactive))
        tally = data["sites"]["0x1006b3d94"]["writes"][0]
        self.assertEqual(tally["register"], "0x57")
        graticule = data["sites"]["0x1006b7c10"]["writes"][0]
        self.assertEqual(graticule["register"], "0x80+t")
        for site, handler, write in (
            ("0x1006b7ae4", "0x1006cb8f4", "0x1006cbed0"),
            ("0x1006b7c10", "0x1006cc018", "0x1006cc1b4"),
            ("0x1006b82ec", "0x1006cc51c", "0x1006cc680"),
        ):
            row = data["sites"][site]
            self.assertEqual(row["handler"], handler)
            self.assertEqual(row["writes"][0]["address"], write)

    def test_resolved_vfa_instances_match_cli_fields(self):
        data = json.loads((ROOT / "docs/evidence/ucp306-control-inventory.json").read_text())
        for prefix in fleet.VFA:
            instances = model_instances(data, prefix)
            self.assertTrue(instances)
            for instance in instances:
                name = instance["name"]
                if name == "tally-target":
                    continue
                if "buffer_length" in instance:
                    self.assertEqual(instance["buffer_length"], 2)
                    self.assertTrue(name.startswith(("graticule-all-", "flip-all-", "umd-all")))
                    self.assertIn(instance["value"], ("on", "off"))
                    continue
                if "layout_bit_offset" in instance:
                    field = name.split("-", 2)[2]
                    capacity = fleet.VFA[prefix][0]
                    if field.startswith("layout-"):
                        if instance["layout_bit_offset"] is None:
                            self.assertIsNone(instance["width"])
                            self.assertIn(instance["encoding"], (
                                "right = x + width - 1", "bottom = y + height - 1"))
                        else:
                            self.assertIn((instance["layout_bit_offset"], instance["width"]),
                                          layout_fields(capacity).values())
                        self.assertEqual(instance["writer"] if "writer" in instance else
                                         instance["layout_writer"], "0x1006a6d10")
                    else:
                        offset, width = tally_fields(capacity)[field]
                        self.assertEqual((instance["layout_bit_offset"], instance["width"]), (offset, width))
                    continue
                value = ("on" if any(word in name for word in ("umd", "flip", "graticule-anamorphic",
                          "graticule-letterbox", "graticule-pillarbox")) else
                         "text" if name.endswith("-text") else "0" if "graticule-" in name else "1")
                if name.endswith("-graticule-preset"):
                    value = instance["value"]
                if "-meter-" in name:
                    value = "0"
                address, mask, bits = fleet.window_field(prefix, name, value)
                self.assertEqual(address, instance["address"], (prefix, name))
                if "length" in instance:
                    self.assertIsNone(mask)
                    self.assertEqual(len(bits), instance["length"])
                else:
                    self.assertEqual(mask, instance["mask"], (prefix, name))

    def test_tally_target_inventory_matches_revision_mapping(self):
        from decimator_net.variants import tally_targets

        data = json.loads((ROOT / "docs/evidence/ucp306-control-inventory.json").read_text())
        for prefix in fleet.VFA:
            labels, mask = tally_targets(prefix)
            target = data["models"][prefix]["tally_target"]
            self.assertEqual(target["address"], 0x57)
            self.assertEqual(target["mask"], mask)
            self.assertEqual([o["label"] for o in target["options"]], list(labels))
            self.assertEqual([o["code"] for o in target["options"]],
                             [i & mask for i in range(len(labels))])
            self.assertEqual(target["writable"], prefix in fleet.TALLY_FIELDS)
            instances = [i for i in model_instances(data, prefix) if i["name"] == "tally-target"]
            self.assertEqual(len(instances), int(bool(labels)))

    def test_converter_graticule_instances_match_cli_fields(self):
        data = json.loads((ROOT / "docs/evidence/ucp306-control-inventory.json").read_text())
        for prefix in fleet.CONVERTER_GRATICULES:
            instances = model_instances(data, prefix)
            fields = [i for i in instances if i["name"] in fleet.CONVERTER_GRATICULE_FIELDS]
            self.assertEqual({i["name"] for i in fields}, set(fleet.CONVERTER_GRATICULE_FIELDS))
            for instance in fields:
                _, address, mask, _ = fleet.fields_for(prefix)[instance["name"]]
                self.assertEqual((instance["address"], instance["mask"]), (address, mask))
                self.assertTrue(data["sites"][instance["site"]]["writes"])
            presets = [i for i in instances if i["name"] == "graticule-preset"]
            self.assertEqual({i["value"] for i in presets}, set(fleet.CONVERTER_GRATICULE_PRESETS))
            self.assertTrue(all(len(data["sites"][i["site"]]["writes"]) == 2 for i in presets))

    def test_converter_panel_instances_match_cli_fields(self):
        data = json.loads((ROOT / "docs/evidence/ucp306-control-inventory.json").read_text())
        for prefix in fleet.CONVERTER_GRATICULES:
            instances = {i["name"]: i for i in model_instances(data, prefix)}
            self.assertEqual(instances["overlay-text"]["length"], 16)
            for name in fleet.CONVERTER_PANEL_FIELDS:
                _, address, mask, _ = fleet.fields_for(prefix)[name]
                self.assertEqual((instances[name]["address"], instances[name]["mask"]), (address, mask))
