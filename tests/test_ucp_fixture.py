import unittest
from pathlib import Path
from xml.etree import ElementTree

from decimator_net.layout import (decode_geometry, decode_tally_fields, tally_fields,
                                  decode_layout_fields, encode_layout_fields, layout_fields)
from decimator_net.layout_catalog import LayoutCatalog

from decimator_net.ucp_fixture import FixtureSession, control_rows


def image():
    raw = bytearray(b"GW" + bytes(510))
    raw[0x7c] = 0xa6
    return bytes(raw)


class CompanionFixtureTests(unittest.TestCase):
    def test_input_aspect_preview_selects_stored_hd_or_sd_without_writing(self):
        original = encode_layout_fields(bytes(512), 4, {
            0: {"window-10": 1, "window-11": 2}, 1: {"window-11": 1}})
        session = FixtureSession({"MQD001": image()}, {"MQD001": original})
        def preview():
            return session.status()["devices"][0]["configuration"]["layout_preview"]
        self.assertEqual(preview()["input_aspect_selection"], ["FILL", "16:9", "16:9", "16:9"])
        session.change("MQD001", "layout-show-input-aspect", "sd")
        self.assertEqual(preview()["input_aspect_selection"], ["4:3", "FILL", "16:9", "16:9"])
        with self.assertRaises(ValueError):
            session.change("MQD001", "layout-show-input-aspect", "unknown")
        session.change("MQD001", "layout-show-input-aspect", "hd")
        self.assertEqual(session.layouts["MQD001"], original)
        self.assertEqual(session.images["MQD001"], image())

    def test_layout_columns_use_native_bounds_and_restore(self):
        capture = (Path(__file__).parent / "fixtures/synthetic-layout-4windows.bin").read_bytes()
        for prefix, capacity in (("MQD", 4), ("VFA", 6)):
            # Synthetic, native-normalized column values on a copy of the synthetic fixture.
            original = encode_layout_fields(capture, capacity, {
                i: {"window-4c": 100, "window-50": 400, "window-54": 70,
                    "window-58": 6, "window-59": 7} for i in range(4)})
            catalog = LayoutCatalog(prefix, {(3, 4, 1): original}, (3, 4, 1))
            session = FixtureSession({prefix + "001": image()}, catalogs={prefix + "001": catalog})
            serial = prefix + "001"
            for key, stored, value, baseline in (("left-x", "window-4c", 101, 100),
                                                ("right-x", "window-50", 401, 400),
                                                ("bar-width", "window-58", 6, 7)):
                field = f"layout-window-2-{key}"
                session.change(serial, field, str(value))
                changed = session.layouts[serial]
                observed = decode_layout_fields(changed, capacity)[1][stored]
                self.assertEqual(observed, value - int(key == "bar-width"))
                bit, width = layout_fields(capacity)[stored]
                delta = int.from_bytes(changed, "little") ^ int.from_bytes(original, "little")
                self.assertEqual(delta & ~(((1 << width)-1) << (1024 + bit)), 0)
                session.change(serial, field, str(baseline))
                self.assertEqual(session.layouts[serial], original)
            for field, value in (("left-x", "2048"), ("right-x", "2048"), ("bar-width", "0"),
                                 ("bar-width", "33")):
                with self.assertRaises(ValueError):
                    session.change(serial, f"layout-window-2-{field}", value)
            self.assertEqual(session.layouts[serial], original)
            session.change(serial, "layout-window-2-right-x", "310")
            with self.assertRaises(ValueError):
                session.change(serial, "layout-window-2-bar-width", "9")
            session.change(serial, "layout-window-2-right-x", "400")
            self.assertEqual(session.layouts[serial], original)
        standalone = FixtureSession({"MQD001": image()}, {"MQD001": capture})
        with self.assertRaises(ValueError):
            standalone.change("MQD001", "layout-window-1-left-x", "49")
        captured_catalog = LayoutCatalog("MQD", {(3, 4, 1): capture}, (3, 4, 1))
        captured = FixtureSession({"MQD001": image()}, catalogs={"MQD001": captured_catalog})
        # A caller-supplied mode is an offline assumption, not device capture evidence.
        captured.change("MQD001", "layout-window-1-left-x", "49")
        self.assertNotEqual(captured.layouts["MQD001"], capture)
        captured.change("MQD001", "layout-window-1-left-x", "48")
        self.assertEqual(captured.layouts["MQD001"], capture)

    def test_unlabeled_column_is_observable_and_never_writable(self):
        capture = (Path(__file__).parent / "fixtures/synthetic-layout-4windows.bin").read_bytes()
        for prefix, capacity in (("MQD", 4), ("VFA", 6)):
            serial = prefix + "001"
            catalog = LayoutCatalog(prefix, {(3, 4, 1): capture}, (3, 4, 1))
            session = FixtureSession({serial: image()}, catalogs={serial: catalog})
            fields = decode_layout_fields(capture, capacity)
            rows = session.status()["devices"][0]["configuration"]["ucp_controls"]
            for index, stored in enumerate(fields, 1):
                field = f"layout-window-{index}-unlabeled-54"
                row = next(row for row in rows if row["field"] == field)
                self.assertEqual(row["value"], str(stored["window-54"]))
                self.assertIsNone(row["ucp_label"])
                self.assertFalse(row["editable"])
                with self.assertRaises(ValueError):
                    session.change(serial, field, "71")
            self.assertEqual(session.layouts[serial], capture)

    def test_all_traced_unlabeled_layout_fields_are_read_only(self):
        import json
        root = Path(__file__).resolve().parents[1]
        trace = json.loads((root / "docs/evidence/ucp306-vfa-layout-aspects-v1.json").read_text())
        menus = json.loads((root / "docs/evidence/ucp306-layout-selectors-unlabeled-v1.json").read_text())
        capture = (root / "tests/fixtures/synthetic-layout-4windows.bin").read_bytes()
        for prefix, bit_key in (("MQD", "bits_four"), ("VFA", "bits_other")):
            serial = prefix + "001"
            catalog = LayoutCatalog(prefix, {(3, 4, 1): capture}, (3, 4, 1))
            session = FixtureSession({serial: image()}, catalogs={serial: catalog})
            rows = {r["field"]: r for r in session.status()["devices"][0]["configuration"]["ucp_controls"]}
            for index in range(4):
                record = int.from_bytes(capture[index*128:(index+1)*128], "little")
                for widget in trace["unlabeled"]:
                    suffix = widget["field"].removeprefix("window-")
                    field = f"layout-window-{index+1}-unlabeled-{suffix}"
                    bit, width = widget[bit_key]
                    row = rows[field]
                    self.assertEqual(row["value"], str((record >> bit) & ((1 << width)-1)))
                    self.assertFalse(row["editable"])
                    self.assertIsNone(row["ucp_label"])
                    if widget["field"] in menus["selectors"]:
                        self.assertEqual([o["label"] for o in row["options"]],
                                         menus["selectors"][widget["field"]]["labels"])
                    with self.assertRaises(ValueError):
                        session.change(serial, field, "0")
            self.assertEqual(session.layouts[serial], capture)

    def test_layout_preview_preferences_are_local_and_per_device(self):
        original = (Path(__file__).parent / "fixtures/synthetic-layout-4windows.bin").read_bytes()
        session = FixtureSession({"MQD001": image(), "MQD002": image()},
                                 {"MQD001": original, "MQD002": original})
        def config(serial):
            return next(d["configuration"] for d in session.status()["devices"] if d["serial"] == serial)
        for field in ("layout-show-border", "layout-show-aspect"):
            session.change("MQD001", field, "1")
            self.assertEqual(config("MQD001")["layout_preview"]["settings"][field], 1)
            svg = ElementTree.fromstring(config("MQD001")["layout_preview"]["svg"])
            tag = "{http://www.w3.org/2000/svg}" + ("rect" if field.endswith("border") else "text")
            self.assertEqual(len(svg.findall(tag)), 5 if field.endswith("border") else 4)
            self.assertEqual(config("MQD002")["layout_preview"]["settings"][field], 0)
            row = next(r for r in config("MQD001")["ucp_controls"] if r["field"] == field)
            self.assertEqual(row["value"], "1")
            with self.assertRaises(ValueError):
                session.change("MQD001", field, "2")
            session.change("MQD001", field, "0")
        self.assertEqual(session.layouts["MQD001"], original)
        self.assertEqual(session.images["MQD001"], image())
        with self.assertRaises(ValueError):
            FixtureSession({"MDA001": image()}).change("MDA001", "layout-show-border", "1")

    def test_displayed_tally_size_round_trip(self):
        original = (Path(__file__).parent / "fixtures/synthetic-layout-4windows.bin").read_bytes()
        for serial, capacity in (("MQD001", 4), ("VFA001", 6)):
            session = FixtureSession({serial: image()}, {serial: original})
            field = "layout-window-2-tally-size"
            baseline = decode_tally_fields(original, capacity)[1]["tally-size-code"] + 1
            for value in (1, 64):
                session.change(serial, field, str(value))
                changed = session.layouts[serial]
                self.assertEqual(decode_tally_fields(changed, capacity)[1]["tally-size-code"], value - 1)
                bit, width = tally_fields(capacity)["tally-size-code"]
                delta = int.from_bytes(changed, "little") ^ int.from_bytes(original, "little")
                self.assertEqual(delta & ~(((1 << width) - 1) << (1024 + bit)), 0)
                session.change(serial, field, str(baseline))
                self.assertEqual(session.layouts[serial], original)
            for value in ("0", "65", "01"):
                with self.assertRaises(ValueError):
                    session.change(serial, field, value)

    def test_layout_catalog_selections_preserve_each_buffer(self):
        original = (Path(__file__).parent / "fixtures/synthetic-layout-4windows.bin").read_bytes()
        catalog = LayoutCatalog("MQD", {(3, 4, 1): original, (2, 4, 1): original,
                                        (3, 2, 1): original[:256], (3, 4, 2): original}, (3, 4, 1))
        session = FixtureSession({"MQD001": image()}, catalogs={"MQD001": catalog})
        for field, value, baseline in (("layout-mode", "2", "3"),
                                       ("layout-windows", "2", "4"),
                                       ("layout-slot", "2", "1")):
            session.change("MQD001", field, value)
            self.assertEqual(catalog.selected[("layout-mode", "layout-windows", "layout-slot").index(field)],
                             int(value))
            session.change("MQD001", field, baseline)
        session.change("MQD001", "layout-slot", "2")
        session.change("MQD001", "layout-window-1-right-inclusive", "950")
        session.change("MQD001", "layout-slot", "1")
        self.assertEqual(session.layouts["MQD001"], original)
        session.change("MQD001", "layout-slot", "2")
        self.assertEqual(decode_geometry(session.layouts["MQD001"])[0]["width"], 951)
        session.change("MQD001", "layout-window-1-right-inclusive", "959")
        self.assertEqual(session.layouts["MQD001"], original)
        with self.assertRaises(ValueError):
            session.change("MQD001", "layout-mode", "0")
        with self.assertRaises(ValueError):
            LayoutCatalog("MQD", {(3, 6, 0): original}, (3, 6, 0))
        with self.assertRaises(ValueError):
            FixtureSession({"MQD001": image()}, catalogs={
                "MQD001": LayoutCatalog("VFA", {(3, 4, 1): original}, (3, 4, 1))})

    def test_buffered_layout_edges_restore_and_model_gates(self):
        path = Path(__file__).parent / "fixtures/synthetic-layout-4windows.bin"
        original = path.read_bytes()
        session = FixtureSession({"MQD001": image()}, {"MQD001": original})
        rows = session.status()["devices"][0]["configuration"]["ucp_controls"]
        edges = {r["field"]: r for r in rows if r["field"].startswith("layout-window-")
                 and any(r["field"].endswith("-" + edge) for edge in
                         ("left", "right-inclusive", "top", "bottom-inclusive"))}
        self.assertEqual(len(edges), 16)
        self.assertEqual(edges["layout-window-1-right-inclusive"]["value"], "959")
        session.change("MQD001", "layout-window-1-right-inclusive", "950")
        changed = session.layouts["MQD001"]
        self.assertEqual(decode_geometry(changed)[0]["width"], 951)
        self.assertEqual(changed[128:], original[128:])
        mask = ((1 << 11) - 1) << 11
        self.assertEqual((int.from_bytes(changed[:6], "little") ^
                          int.from_bytes(original[:6], "little")) & ~mask, 0)
        session.change("MQD001", "layout-window-1-right-inclusive", "959")
        self.assertEqual(session.layouts["MQD001"], original)
        self.assertEqual(session.images["MQD001"], image())
        for field, value in (("layout-window-1-left", "1000"),
                             ("layout-window-1-top", "2048"),
                             ("layout-window-5-left", "0"),
                             ("layout-window-1-top", "-1")):
            with self.assertRaises(ValueError):
                session.change("MQD001", field, value)
            self.assertEqual(session.layouts["MQD001"], original)
        with self.assertRaises(ValueError):
            FixtureSession({"CLD001": image()}, {"CLD001": original})
        with self.assertRaises(ValueError):
            FixtureSession({"MQD001": image()}, {"MQD001": original + original})
        self.assertEqual(path.read_bytes(), original)

    def test_buffered_tally_codes_preserve_neighbor_bits(self):
        original = (Path(__file__).parent / "fixtures/synthetic-layout-4windows.bin").read_bytes()
        for serial, capacity in (("MQD001", 4), ("VFA001", 6)):
            session = FixtureSession({serial: image()}, {serial: original})
            for name, (bit, width) in tally_fields(capacity).items():
                code_name = name if name.endswith("-code") else name + "-code"
                field = f"layout-window-2-{code_name}"
                before = decode_tally_fields(original, capacity)[1][name]
                after = (before + 1) % (1 << width)
                session.change(serial, field, str(after))
                changed = session.layouts[serial]
                self.assertEqual(decode_tally_fields(changed, capacity)[1][name], after)
                delta = int.from_bytes(changed, "little") ^ int.from_bytes(original, "little")
                self.assertEqual(delta & ~(((1 << width)-1) << (1024+bit)), 0)
                with self.assertRaises(ValueError):
                    session.change(serial, field, str(1 << width))
                session.change(serial, field, str(before))
                self.assertEqual(session.layouts[serial], original)
        session = FixtureSession({"MDA001": image()}, {"MDA001": original})
        with self.assertRaises(ValueError):
            session.change("MDA001", "layout-window-1-tally-x-offset-code", "1")

    def test_kpa_input_statuses_use_independent_register_pairs(self):
        for prefix in ("KPA", "KPB"):
            raw = bytearray(image())
            raw[0x10:0x17] = bytes((4, 0x60, 0x20, 0x6a, 0, 0x20, 0x78))
            rows = {r["field"]: r for r in control_rows(prefix, raw)}
            for field, expected, label in (
                ("sdi-input-status", "HD 1920x1080i60", "SDI Input Status"),
                ("hdmi-input-status", "3G-B 1920x1080p60", "HDMI Input Status"),
                ("genlock-input-status", "12G 3840x2160p60", "Genlock Input Status"),
            ):
                self.assertEqual((rows[field]["value"], rows[field]["ucp_label"]), (expected, label))
                self.assertFalse(rows[field]["editable"])

    def test_kpa_genlock_status_native_branches_are_read_only(self):
        cases = [
            (0, 0, "Unlocked "),
            (0, 0x40, "SD 720x480i59.94"),
            (1, 0x40, "SD 720x576i50"),
            (0, 0x50, "ED 720x480p59.94"),
            (1, 0x50, "ED 720x576p50"),
            (4, 0x60, "HD 1920x1080i60"),
            (6, 0x60, "HD 1920x1080i50"),
            (0x20, 0x68, "3G-A 1920x1080p60"),
            (0x20, 0x6a, "3G-B 1920x1080p60"),
            (0x21, 0x6c, "3G-A 1920x1080p59.94"),
            (0x20, 0x70, "6G 3840x2160p30"),
            (0x20, 0x78, "12G 3840x2160p60"),
            (0, 0x58, "640x350p85.08"),
            (255, 0x50, "ED 720x576p50"),
            (4, 0x48, None),
        ]
        for prefix in ("KPA", "KPB"):
            for low, status, expected in cases:
                with self.subTest(prefix=prefix, low=low, status=status):
                    raw = bytearray(image())
                    raw[0x15], raw[0x16] = low, status
                    session = FixtureSession({prefix + "001": raw})
                    row = next(r for r in control_rows(prefix, raw) if r["field"] == "genlock-input-status")
                    self.assertEqual(row["value"], expected)
                    self.assertEqual(row["ucp_label"], "Genlock Input Status")
                    self.assertFalse(row["editable"])
                    with self.assertRaises(ValueError):
                        session.change(prefix + "001", "genlock-input-status", "on")
                    self.assertEqual(session.images[prefix + "001"], bytes(raw))
        for prefix in ("CLD", "CLE", "CLF"):
            self.assertNotIn("genlock-input-status", {r["field"] for r in control_rows(prefix, image())})

    def test_tally_target_labels_and_ambiguous_oba_feedback(self):
        from decimator_net import fleet

        for prefix, (_, _, choices) in fleet.TALLY_FIELDS.items():
            raw = bytearray(image())
            for value, code in choices.items():
                raw[0x57] = 0xa0 | code
                row = next(r for r in control_rows(prefix, raw) if r["field"] == "tally-target")
                self.assertTrue(row["editable"])
                self.assertEqual(row["ucp_label"], "Apply Tally to")
                self.assertEqual(row["value"], value)
                self.assertEqual({o["value"]: o["label"] for o in row["options"]},
                                 {key: key.replace("-", " ").title() for key in choices})
        for bit, expected in ((0, "border-or-tally-boxes"), (1, "outside-safe-action")):
            raw = bytearray(image())
            raw[0x57] = 0xa0 | bit
            session = FixtureSession({"OBA001": raw})
            row = next(r for r in control_rows("OBA", raw) if r["field"] == "tally-target")
            self.assertEqual(row["value"], expected)
            self.assertEqual(row["ucp_label"], "Apply Tally to")
            self.assertFalse(row["editable"])
            with self.assertRaises(ValueError):
                session.change("OBA001", "tally-target", "tally-boxes")
            self.assertEqual(session.images["OBA001"], bytes(raw))

    def test_kpa_hdmi_input_type_native_codes_and_read_only_gate(self):
        for prefix in ("KPA", "KPB"):
            raw = bytearray(image())
            raw[0x12], raw[0x13] = 4, 0x60  # native HD format 4
            for packing, packing_label in enumerate(("8-bit RGB 4:4:4", "12-bit YCbCr 4:2:2",
                                                      "8-bit YCbCr 4:4:4", "8-bit RGB 4:4:4")):
                for colour, suffix in enumerate((" / ITU-R BT.601", " / ITU-R BT.709",
                                                  " / ITU-R BT.2020", "")):
                    raw[0x14] = 0xa0 | (colour << 2) | packing
                    session = FixtureSession({prefix + "001": bytes(raw)})
                    rows = session.status()["devices"][0]["configuration"]["ucp_controls"]
                    row = next(r for r in rows if r["field"] == "hdmi-input-type")
                    self.assertEqual(row["value"], packing_label + suffix)
                    self.assertEqual(row["ucp_label"], "HDMI Input Type")
                    self.assertFalse(row["editable"])
                    with self.assertRaises(ValueError):
                        session.change(prefix + "001", "hdmi-input-type", "RGB")
            raw[0x13] = 0
            row = next(r for r in control_rows(prefix, raw) if r["field"] == "hdmi-input-type")
            self.assertIsNone(row["value"])
            raw[0x13], raw[0x12] = 0x60, 0xff
            self.assertIsNone(next(r for r in control_rows(prefix, raw)
                                   if r["field"] == "hdmi-input-type")["value"])
            for status, code, available in ((0x60, 6, True), (0x50, 1, True),
                                             (0x50, 0, False), (0x48, 4, False),
                                             (0x40, 1, True), (0x40, 0, False),
                                             (0x58, 0, True),
                                             (0x10, 4, False)):
                raw[0x13], raw[0x12] = status, code
                value = next(r for r in control_rows(prefix, raw)
                             if r["field"] == "hdmi-input-type")["value"]
                self.assertEqual(value is not None, available)
        for prefix in ("CLD", "CLE", "CLF", "LXA"):
            self.assertNotIn("hdmi-input-type", {r["field"] for r in control_rows(prefix, image())})

    def test_mixed_test_audio_is_a_real_restorable_option(self):
        original = image()
        session = FixtureSession({"MQC001": original})
        session.change("MQC001", "test-audio", "mixed")
        rows = session.status()["devices"][0]["configuration"]["ucp_controls"]
        self.assertTrue(next(row for row in rows if row["field"] == "test-audio")["editable"])
        session.change("MQC001", "test-audio", "off")
        self.assertEqual(session.images["MQC001"], original)

    def test_text_can_equal_a_display_sentinel(self):
        for text in ("mixed", "custom"):
            with self.subTest(text=text):
                session = FixtureSession({"MQD001": image()})
                session.change("MQD001", "window-1-text", text)
                session.change("MQD001", "window-1-text", "")
                self.assertEqual(session.images["MQD001"], image())

    def test_stock_labels_and_capacity_limited_menus(self):
        rows = {row["field"]: row for row in control_rows("MQD", image())}
        self.assertEqual(rows["tally-target"]["ucp_label"], "Apply Tally to")
        self.assertEqual(rows["meter-combination"]["options"][0]["label"], "Bar and Float")
        for field in ("window-count", "multiview-audio"):
            self.assertEqual([option["value"] for option in rows[field]["options"]],
                             ["1", "2", "3", "4"])
        raw = bytearray(image())
        raw[0x35] = 15
        rows = {row["field"]: row for row in control_rows("MQD", raw)}
        self.assertIsNone(rows["window-count"]["value"])
        self.assertFalse(rows["window-count"]["editable"])

    def test_numbered_test_patterns_use_stock_labels(self):
        rows = {row["field"]: row for row in control_rows("KPA", image())}
        self.assertEqual(rows["converter-test-pattern"]["options"][0]["label"], "1. SMPTE HD Bars")

    def test_converter_input_status_is_read_only(self):
        for prefix in ("CLD", "LXA"):
            with self.subTest(prefix=prefix):
                session = FixtureSession({prefix + "001": image()})
                rows = session.status()["devices"][0]["configuration"]["ucp_controls"]
                status = next(row for row in rows if row["field"] == "sdi-input-status")
                self.assertEqual(status["ucp_label"], "SDI Input Status")
                self.assertFalse(status["editable"])
                with self.assertRaises(ValueError):
                    session.change(prefix + "001", "sdi-input-status", "locked")

    def test_priority_controls_change_read_and_restore(self):
        for prefix, field, requested, baseline, address, expected in (
            ("KPA", "sdi-output", "scaler", "sdi", 0x31, 2),
            ("CLA", "sdi-audio-pair-2", "off", "group-1-pair-1", 0x3a, 0x80),
            ("LXA", "lx-output-mode", "sdi-both", "auto", 0x37, 2),
            ("MQD", "meter-combination", "bar", "bar-and-float", 0x7c, 0xa2),
            ("MQC", "umd-foreground", "red-25", "none", 0x60, 20),
        ):
            with self.subTest(prefix=prefix):
                serial = prefix + "001"
                original = image()
                session = FixtureSession({serial: original})
                session.change(serial, field, requested)
                self.assertEqual(session.images[serial][address], expected)
                rows = session.status()["devices"][0]["configuration"]["ucp_controls"]
                self.assertEqual(next(r["value"] for r in rows if r["field"] == field), requested)
                session.change(serial, field, baseline)
                self.assertEqual(session.images[serial], original)

    def test_disabled_and_unknown_controls_do_not_change_image(self):
        session = FixtureSession({"MQD001": image()})
        for field, value in (("auto-save", "on"), ("unknown", "on"), ("meter-combination", "bogus")):
            with self.assertRaises(ValueError):
                session.change("MQD001", field, value)
            self.assertEqual(session.images["MQD001"], image())
        self.assertNotIn("meter-combination", {r["field"] for r in control_rows("MPA", image())})
        with self.assertRaises(ValueError):
            session.change("OTHER", "sdi-output", "sdi")


if __name__ == "__main__":
    unittest.main()
