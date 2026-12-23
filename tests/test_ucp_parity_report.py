import json
from pathlib import Path
import re
import hashlib
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
try:
    import ucp_parity_report as report
finally:
    sys.path.pop(0)


class ParityReportTests(unittest.TestCase):
    def test_layout_selector_headings_and_device_write_gates(self):
        ledger = json.loads((ROOT / "docs/evidence/ucp306-parity-v1.json").read_text())
        evidence = json.loads((ROOT / "docs/evidence/ucp306-layout-selectors-unlabeled-v1.json").read_text())
        for prefix in report.fleet.VFA:
            sites = {row["field"].get("stored_field"): row for row in ledger["models"][prefix]["sites"]
                     if isinstance(row.get("field"), dict)}
            for field, selector in evidence["selectors"].items():
                row = sites[field]
                self.assertTrue(row["offline_edit_disabled"])
                self.assertFalse(row["hardware_write_enabled"])
                if field in ("window-24", "window-30", "window-59"):
                    self.assertEqual(row["label"], "Meters vertical span" if field == "window-59" else "Size")
                    self.assertEqual(row["field"]["scope"], "local staged layout")
                    self.assertFalse(row["field"]["read_only_fixture"])
                else:
                    self.assertFalse(row["label"])
                    self.assertTrue(row["field"]["read_only_fixture"])
                self.assertEqual(row["menu_options"], selector["labels"])
                self.assertEqual([item["label"] for item in row["traced_menu"]["items"]], selector["labels"])

    def test_evidence_gaps_are_independent_of_mapping_confidence(self):
        ledger = json.loads((ROOT / "docs/evidence/ucp306-parity-v1.json").read_text())
        for model in ledger["models"].values():
            for gap, count in model["counts"]["evidence_gaps"].items():
                self.assertEqual(count, sum(gap in site["evidence_gaps"] for site in model["sites"]))
            identity = next(site for site in model["sites"] if site["control"] == "custom-name")
            self.assertIn("wire-address-and-persistence-unverified", identity["evidence_gaps"])
            self.assertIn("firmware-gate-unverified", identity["evidence_gaps"])

    def test_meter_bulk_sites_have_distinct_buffered_handlers(self):
        models = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        for prefix in report.fleet.VFA_AUDIO_METERS:
            sites = {site["site"]: site for site in models[prefix]["sites"]}
            for site, side in (("0x1006b659c", "left"), ("0x1006b6650", "right")):
                row = sites[site]
                self.assertEqual(row["control"], f"meter-pairs-{side}-all")
                self.assertEqual(row["handler"], "0x1006c9534")
                self.assertEqual(row["field"]["length"], report.fleet.meter_buffer_span(prefix)[1])
                self.assertFalse(row["offline_edit_disabled"])
                self.assertFalse(row["hardware_write_enabled"])
    def test_converter_text_catalog_and_static_write(self):
        models = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        evidence = json.loads((ROOT / "docs/evidence/ucp306-converter-text-v1.json").read_text())
        catalog = json.loads((ROOT / "src/decimator_net/ucp_catalog.json").read_text())["models"]
        for prefix, model in models.items():
            rows = [site for site in model["sites"] if site["control"] == "overlay-text"]
            if prefix not in report.fleet.CONVERTER_GRATICULES:
                self.assertFalse(rows)
                continue
            self.assertEqual(len(rows), 1)
            row = rows[0]
            family = "KPA family" if prefix in report.fleet.KPA_FAMILY else "CPA family"
            self.assertEqual(row["site"], evidence["families"][family]["constructor"])
            self.assertEqual(row["label"], "Text")
            self.assertFalse(row["offline_edit_disabled"])
            self.assertFalse(row["hardware_write_enabled"])
            self.assertEqual((row["field"]["address"], row["field"]["length"]), (0xc0, 16))
            self.assertFalse(row["refresh"]["field_verified"])
            self.assertEqual(catalog[prefix]["overlay-text"]["label"], "Text")

    @unittest.skipUnless((ROOT / "UCP 3.0.6 ARM.app/Contents/MacOS/ucp").exists(),
                         "pinned UCP executable is not available")
    def test_converter_text_native_instructions(self):
        from tools.ucp_converter_text_trace import check
        from tools.ucp_kpa_format_trace import Image
        evidence = json.loads((ROOT / "docs/evidence/ucp306-converter-text-v1.json").read_text())
        self.assertEqual(check(Image((ROOT / "UCP 3.0.6 ARM.app/Contents/MacOS/ucp").read_bytes())), evidence)
    def test_layout_widget_labels_and_unknown_gate(self):
        from decimator_net.layout import layout_fields
        evidence = json.loads((ROOT / "docs/evidence/ucp306-layout-unlabeled-trace.json").read_text())
        models = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        for prefix, (capacity, *_) in report.fleet.VFA.items():
            sites = {s["site"]: s for s in models[prefix]["sites"]}
            fields = layout_fields(capacity)
            for widget in evidence["widgets"]:
                row = sites[widget["site"]]
                trace = row["native_evidence"]["unlabeled_layout_widget"]
                self.assertEqual((int(trace["record_bit"], 16), trace["width"]),
                                 fields["window-" + trace["runtime_offset"][2:]])
                self.assertEqual(trace["display_add"], widget["display_add"])
                if widget["label"]:
                    self.assertEqual(row["label"], widget["label"])
                    self.assertFalse(row["offline_edit_disabled"])
                    self.assertEqual(row["confidence"]["mapping"], "static-only")
                elif widget["runtime_offset"] == "0x54":
                    self.assertTrue(row["offline_edit_disabled"])
                    self.assertEqual(row["field"]["scope"], "local staged layout")
                    self.assertFalse(row["field"]["read_only_fixture"])
                    self.assertEqual(row["field"]["stored_field"], "window-54")
                else:
                    self.assertTrue(row["offline_edit_disabled"])
                    self.assertEqual(row["confidence"]["mapping"], "static-only")
                    self.assertTrue(row["field"]["disabled"])

    def test_layout_selectors_and_commands_have_separate_scopes(self):
        models = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        for prefix in report.fleet.VFA:
            sites = {s["site"]: s for s in models[prefix]["sites"]}
            for pc, (name, label, handler) in report.VFA_LAYOUT_CONTROLS.items():
                row = sites[hex(2**32 + pc)]
                self.assertEqual((row["control"], row["label"], row["handler"]), (name, label, handler))
                self.assertFalse(row["hardware_write_enabled"])
                if name in ("layout-mode", "layout-windows", "layout-slot"):
                    self.assertFalse(row["offline_edit_disabled"])
                    self.assertEqual(row["refresh"]["layout_reader"], "0x1006a951c")
                    self.assertTrue(row["traced_menu"]["items"])
                else:
                    self.assertTrue(row["offline_edit_disabled"])
            mode = sites["0x1006b3f3c"]
            slot = sites["0x1006b4140"]
            self.assertEqual(mode["menu_options"], [i["label"] for i in mode["traced_menu"]["items"]])
            self.assertEqual(slot["menu_options"], [i["label"] for i in slot["traced_menu"]["items"]])

    def test_graticule_all_selectors_are_traced_but_disabled(self):
        models = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        evidence = json.loads((ROOT / "docs/evidence/ucp306-vfa-graticule-all-selectors.json").read_text())
        for prefix in report.fleet.VFA:
            sites = {s["site"]: s for s in models[prefix]["sites"]}
            for item in evidence["controls"]:
                row = sites[item["site"]]
                self.assertEqual(row["label"], item["label"])
                self.assertEqual(row["handler"], evidence["callback"])
                self.assertEqual(row["field"]["address"], 0x80)
                self.assertTrue(row["offline_edit_disabled"])
                self.assertFalse(row["hardware_write_enabled"])

    @unittest.skipUnless((ROOT / "UCP 3.0.6 ARM.app/Contents/MacOS/ucp").exists(),
                         "pinned UCP executable is not available")
    def test_graticule_selector_native_strings_and_write_instruction(self):
        from tools.ucp_native_slice import extract
        data = (ROOT / "UCP 3.0.6 ARM.app/Contents/MacOS/ucp").read_bytes()
        evidence = json.loads((ROOT / "docs/evidence/ucp306-vfa-graticule-all-selectors.json").read_text())
        for control in evidence["controls"]:
            raw = extract(data, int(control["string_address"], 16), 64)
            length = int.from_bytes(raw[8:12], "little")
            self.assertEqual(raw[12:12 + length*2].decode("utf-16le"), control["label"])
        code = extract(data, int(evidence["callback"], 16), evidence["callback_bytes"])
        self.assertEqual(hashlib.sha256(code).hexdigest(), evidence["callback_sha256"])
        address = int(evidence["write_call"], 16)
        instruction, = struct.unpack("<I", extract(data, address, 4))
        self.assertEqual(instruction >> 26, 0b100101)
        displacement = instruction & 0x3ffffff
        if displacement & (1 << 25):
            displacement -= 1 << 26
        self.assertEqual(address + 4*displacement, int(evidence["write_helper"], 16))

    def test_kpa_hdmi_input_type_read_only_and_model_gate(self):
        models = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        for prefix in ("KPA", "KPB", "CLD", "CLE", "CLF"):
            rows = [s for s in models[prefix]["sites"] if s["control"] == "hdmi-input-type"]
            if prefix not in ("KPA", "KPB"):
                self.assertFalse(rows)
                continue
            row = rows[0]
            self.assertTrue(row["field"]["read_only"])
            self.assertEqual(row["refresh"]["available"], prefix in ("KPA", "KPB"))
            self.assertEqual((row["refresh"]["address"], row["refresh"]["mask"]), (0x14, 15))
            self.assertTrue(row["offline_edit_disabled"])

    def test_custom_name_commits_are_separate_and_disabled(self):
        models = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        for prefix, change, commit in (("LXA", "0x10069f27c", "0x10069f294"),
                                       ("KPA", "0x1006e0bd8", "0x1006e0bf0"),
                                       ("MQD", "0x1006c1484", "0x1006c149c")):
            row = next(s for s in models[prefix]["sites"] if s["control"] == "custom-name")
            self.assertEqual(row["label"], "Custom Name")
            self.assertEqual((row["field"]["change_handler"], row["field"]["commit_handler"]),
                             (change, commit))
            self.assertTrue(row["offline_edit_disabled"])
            self.assertFalse(row["hardware_write_enabled"])
            self.assertNotIn("custom-name", report.fleet.decode_controls(prefix, b"GW" + bytes(510)))

    def test_hidden_genlock_source_is_not_an_editable_control(self):
        for prefix in report.fleet.KPA_FAMILY:
            self.assertNotIn("genlock-source", report.fleet.fields_for(prefix))
        trace = json.loads((ROOT / "docs/evidence/ucp306-kpa-genlock-source-trace.json").read_text())
        self.assertEqual([item["code"] for item in trace["options"]], [0, 0x20, 0x40])
        self.assertEqual(trace["mask"], 0x60)

    def test_gpi_visibility_and_full_byte_write_remain_disabled(self):
        models = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        two = {"MQC", "MQD", "VLA", "VLB"}
        three = {"VPA", "VPB"}
        for prefix in report.fleet.VFA:
            sites = [s for s in models[prefix]["sites"] if s["site"] == "0x1006b91e8"]
            self.assertEqual(bool(sites), prefix in two | three, prefix)
            if not sites:
                continue
            row = sites[0]
            size = 3 if prefix in three else 2
            self.assertEqual(row["control"], "gpi-configuration")
            self.assertEqual(row["label"], "GPI Configuration")
            self.assertEqual([i["code"] for i in row["traced_menu"]["items"]], list(range(size)))
            self.assertEqual((row["field"]["address"], row["field"]["mask"]),
                             (0x56, 3 if size == 3 else 1))
            self.assertEqual(row["refresh"]["address"], 0x56)
            self.assertTrue(row["offline_edit_disabled"])
            self.assertFalse(row["hardware_write_enabled"])

    def test_tally_stock_write_and_alias_are_explicit(self):
        models = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        for prefix, mask in (("MQD", 1), ("VFA", 3), ("OBA", 1)):
            row = next(s for s in models[prefix]["sites"] if s["control"] == "tally-target")
            self.assertEqual(row["field"]["stock_write"]["mask"], mask)
            self.assertEqual(row["field"]["stock_write"]["length"], 1)
            self.assertEqual(row["offline_edit_disabled"], prefix == "OBA")

    def test_converter_audio_and_setup_traces(self):
        models = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        for prefix in ("CLA", "CLB", "CLC"):
            sites = {r["control"]: r for r in models[prefix]["sites"] if r["control"]}
            for name, address, mask in (("sdi-audio-pair-1", 0x3a, 15),
                                        ("hdmi-audio-pair-4", 0x39, 240),
                                        ("lcd-off-time", 0x35, 7)):
                row = sites[name]
                self.assertEqual((row["refresh"]["address"], row["refresh"]["mask"]), (address, mask))
                self.assertFalse(row["offline_edit_disabled"])
                self.assertTrue(row["traced_menu"]["items"])
            self.assertTrue(sites["auto-save"]["offline_edit_disabled"])

    def test_vfa_meter_colour_setup_native_traces(self):
        models = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        for prefix in ("MQD", "MQC"):
            sites = {s["site"]: s for s in models[prefix]["sites"]}
            for site, control, routine, address, mask in (
                ("0x1006b6b24", "meter-combination", "0x1006ca060", 0x7c, 6),
                ("0x1006b84d4", "background-colour", "0x1006cc6c0", 0x54, 7),
                ("0x1006b87d4", "umd-foreground", "0x1006cc8c8", 0x60, 31),
            ):
                row = sites[site]
                self.assertEqual(row["control"], control)
                self.assertEqual(row["native_evidence"]["routine"], routine)
                self.assertTrue(row["native_evidence"]["decompilation_available"])
                self.assertEqual((row["refresh"]["address"], row["refresh"]["mask"]), (address, mask))
                self.assertFalse(row["offline_edit_disabled"])
        mqd = {s["site"]: s for s in models["MQD"]["sites"]}
        self.assertEqual(mqd["0x1006b9778"]["refresh"]["mask"], 7)
        self.assertEqual([item["label"] for item in mqd["0x1006b9778"]["traced_menu"]["items"]],
                         ["None", "Output Select", "Multi-View Windows", "Multi-View Layouts"])
        self.assertTrue(mqd["0x1006b96b0"]["offline_edit_disabled"])
        for prefix, hidden in (("MPA", "0x1006b6b24"), ("MQC", "0x1006b9778")):
            self.assertNotIn(hidden, {s["site"] for s in models[prefix]["sites"]})

    def test_layout_panel_local_controls_and_destructive_reset(self):
        models = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        for prefix in ("MQD", "MQC", "MDA", "VPA"):
            sites = {s["site"]: s for s in models[prefix]["sites"]}
            for pc, (name, label, handler, scope, options) in report.VFA_LAYOUT_PANEL_SITES.items():
                row = sites[hex(2**32 + pc)]
                self.assertEqual((row["control"], row["label"]), (name, label))
                self.assertEqual(row["native_evidence"]["routine"], hex(2**32 + handler))
                self.assertEqual(row["field"]["scope"], scope)
                self.assertTrue(row["offline_edit_disabled"])
                self.assertFalse(row["hardware_write_enabled"])
                if options:
                    self.assertEqual([item["label"] for item in row["traced_menu"]["items"]], list(options))

    def test_umd_justify_native_gate_and_hidden_command(self):
        models = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        for prefix in report.fleet.VFA:
            sites = {s["site"]: s for s in models[prefix]["sites"]}
            self.assertNotIn("0x1006b6478", sites)
            if prefix in report.fleet.VFA_UMD_JUSTIFY:
                row = sites["0x1006b6418"]
                self.assertEqual(row["control"], "umd-justify")
                self.assertEqual(row["native_evidence"]["routine"], "0x1006c934c")
                self.assertEqual((row["refresh"]["address"], row["refresh"]["mask"]), (0x62, 3))
                self.assertEqual([i["label"] for i in row["traced_menu"]["items"]],
                                 ["Centre", "Left", "Right"])
            else:
                self.assertNotIn("0x1006b6418", sites)

    def test_masked_fields_match_literal_native_write_addresses(self):
        ledger = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        handlers = json.loads(report.HANDLERS.read_text())["handlers"]
        checked = set()
        for model in ledger.values():
            for site in model["sites"]:
                field = site.get("field") or {}
                routine = site["native_evidence"]["routine"]
                key = (site["control"], routine, field.get("address"))
                if key in checked or field.get("semantics") != "read-modify-write masked byte":
                    continue
                addresses = set()
                for write in handlers.get(routine, {}).get("writes", []):
                    args = write["arguments"].split(",")
                    if len(args) >= 4 and args[-1].strip() == "1":
                        address = args[-2].strip()
                        if re.fullmatch(r"0x[0-9a-f]+", address):
                            addresses.add(int(address, 16))
                if addresses:
                    self.assertIn(field["address"], addresses, key)
                    checked.add(key)
        self.assertGreater(len(checked), 80)

    def test_vfa_loop_visibility_and_native_masks(self):
        ledger = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        for prefix in ("MDA", "MDB"):
            sites = {s["site"]: s for s in ledger[prefix]["sites"]}
            for site, name, routine, mask in (
                ("0x1006b2d4c", "loop-1-to-2", "0x1006c19ec", 1),
                ("0x1006b2e2c", "loop-3-to-4", "0x1006c1b14", 2),
            ):
                row = sites[site]
                self.assertEqual(row["control"], name)
                self.assertEqual(row["native_evidence"]["routine"], routine)
                self.assertTrue(row["native_evidence"]["decompilation_available"])
                self.assertEqual((row["refresh"]["address"], row["refresh"]["mask"]), (0x24, mask))
                self.assertEqual([item["label"] for item in row["traced_menu"]["items"]], ["No", "Yes"])
                self.assertFalse(row["offline_edit_disabled"])
        for prefix in ("MQD", "MQC"):
            sites = {s["site"] for s in ledger[prefix]["sites"]}
            self.assertNotIn("0x1006b2d4c", sites)
            self.assertNotIn("0x1006b2e2c", sites)

    def test_kpa_aspect_labels_and_preview_callbacks(self):
        ledger = report.generate(json.loads(report.INVENTORY.read_text()))["models"]
        for prefix in report.fleet.KPA_FAMILY:
            sites = {s["site"]: s for s in ledger[prefix]["sites"]}
            for site, label, address in (("0x1006d0fd0", "SD Input Aspect", 0x23),
                                         ("0x1006d102c", "SD Output Aspect", 0x24)):
                row = sites[site]
                self.assertEqual(row["label"], label)
                self.assertEqual((row["refresh"]["address"], row["refresh"]["mask"]), (address, 3))
                self.assertEqual(row["field"]["address"], address)
                self.assertEqual([item["label"] for item in row["traced_menu"]["items"]],
                                 ["4:3", "14:9", "16:9"])
            for site in ("0x1006d158c", "0x1006d1670", "0x1006d1870"):
                self.assertTrue(sites[site]["field"]["ui_only"])
                self.assertTrue(sites[site]["offline_edit_disabled"])

    def test_vfa_native_menus_and_callback_links(self):
        inventory = json.loads(report.INVENTORY.read_text())
        ledger = report.generate(inventory)["models"]
        for prefix in ("MQD", "MDB", "MQC", "VPA"):
            sites = {s["site"]: s for s in ledger[prefix]["sites"]}
            fmt = sites["0x1006b361c"]
            self.assertEqual(fmt["native_evidence"]["routine"], "0x1006c21b8")
            self.assertEqual(fmt["refresh"]["routine_candidate"], "0x1006bbe84")
            self.assertEqual((fmt["refresh"]["address"], fmt["refresh"]["mask"]), (0x32, 0x1f))
            self.assertFalse(fmt["refresh"]["field_verified"])
            menu = fmt["traced_menu"]["items"]
            self.assertEqual(menu[0], {"label": "SD 720x480i59.94", "value": "480i59.94", "code": 0})
            self.assertEqual(menu[-1], {"label": "3G 1920x1080p50", "value": "1080p50",
                                        "code": 27 if prefix == "MDB" else 25})
            self.assertEqual(len(menu), 21 if prefix == "MDB" else 26)
            self.assertEqual(len(sites["0x1006b36b4"]["field"]["choices"]),
                             report.fleet.VFA[prefix][0])
            self.assertEqual(len(sites["0x1006b3b00"]["traced_menu"]["items"]), 2)

    def test_ledger_matches_inventory_and_generator(self):
        inventory = json.loads(report.INVENTORY.read_text())
        ledger = json.loads(report.OUTPUT.read_text())
        self.assertEqual(ledger, report.generate(inventory))
        self.assertEqual(report.SUMMARY.read_text(), report.summary(ledger))
        self.assertEqual(ledger["denominators"], {"prefixes": 30, "unique_construction_sites": 616})
        self.assertFalse(ledger["hardware_writes_enabled"])
        for prefix, model in ledger["models"].items():
            counts = model["counts"]
            self.assertEqual(counts["interactive_sites"],
                             counts["static_only_sites"] + counts["unknown_sites"] + counts["hardware_verified_sites"])
            if prefix != "CLD":
                self.assertEqual(counts["hardware_verified_sites"], 0)
            self.assertTrue(all(not site["hardware_write_enabled"] for site in model["sites"]))
        self.assertGreater(ledger["models"]["CLD"]["counts"]["hardware_verified_sites"], 0)
        for sample in report.meter_samples().values():
            self.assertEqual(sample["before"], sample["restored"])
            self.assertEqual(sample["firmware"], "2.0")
        self.assertNotIn("meter-combination", report.meter_samples())
        oba = ledger["models"]["OBA"]["sites"]
        self.assertTrue(next(s for s in oba if s["control"] == "tally-target")["offline_edit_disabled"])
        lx = ledger["models"]["LXA"]["sites"]
        self.assertTrue(any(s["control"] == "lx-output-mode" and not s["offline_edit_disabled"] for s in lx))
