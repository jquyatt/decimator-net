import json
import io
from pathlib import Path
import platform
import shutil
import unittest
import xml.etree.ElementTree as ET

from decimator_net import fleet
from decimator_net.converter_geometry import input_rectangle
from decimator_net.ucp_fixture import FixtureSession, converter_preview_controls, handler_for
from tools.ucp_kpa_preview_trace import build
from tools.ucp_kpa_geometry_check import check

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path("/private/tmp/ucp-dmg-executable")
EVIDENCE = ROOT / "docs/evidence/ucp306-kpa-preview-v1.json"


class ConverterPreviewTests(unittest.TestCase):
    def test_local_selections_and_exact_restore(self):
        controls = converter_preview_controls()
        self.assertEqual([len(c["items"]) for c in controls.values()], [72, 11])
        self.assertEqual(controls["output-mode-preview-input"]["items"][71]["label"],
                         "VESA 2728x1536 (341:192)")
        self.assertEqual(controls["output-mode-preview-output"]["items"][10]["label"],
                         "6G/12G 4096x2160 (256:135)")
        raw = b"GW" + bytes(range(256)) + bytes(254)
        for prefix in fleet.KPA_FAMILY:
            controls = converter_preview_controls(prefix)
            compact = prefix in {"CLD", "CLE", "CLF"}
            self.assertEqual([len(c["items"]) for c in controls.values()],
                             [54, 9] if compact else [72, 11])
            if compact:
                self.assertEqual(controls["output-mode-preview-input"]["items"][9]["label"],
                                 "VESA 640x350 (64:35)")
                self.assertEqual(controls["output-mode-preview-input"]["items"][32]["label"],
                                 "VESA 1280x768 (5:3)")
            serial, other = prefix + "001", prefix + "002"
            session = FixtureSession({serial: raw, other: raw})
            last = str(len(controls["output-mode-preview-input"]["items"]) - 1)
            session.change(serial, "output-mode-preview-input", last)
            config = next(d["configuration"] for d in session.status()["devices"] if d["serial"] == serial)
            self.assertEqual(config["converter_preview"]["labels"]["output-mode-preview-input"],
                             "VESA 2728x1536 (341:192)")
            record = config["converter_preview"]["native_mode_records"]["output-mode-preview-input"]
            self.assertEqual((record["width"], record["height"]),
                             (2048, 1152) if compact else (2728, 1536))
            self.assertEqual(record["label_matches"], not compact)
            session.change(serial, "output-mode-preview-output", "8")
            config = next(d["configuration"] for d in session.status()["devices"] if d["serial"] == serial)
            self.assertEqual(config["converter_preview"]["native_mode_records"]["output-mode-preview-output"]["width"], 2048)
            session.change(serial, "output-mode-preview-output", "0")
            if compact:
                for field, value in (("output-mode-preview-input", "54"),
                                     ("output-mode-preview-output", "9")):
                    with self.assertRaises(ValueError):
                        session.change(serial, field, value)
            session.change(serial, "output-mode-preview-input", "0")
            for field, control in controls.items():
                for item in control["items"]:
                    session.change(serial, field, item["value"])
                    self.assertEqual(session.converter_previews[serial][field], item["value"])
                    self.assertEqual(session.converter_previews[other][field], "0")
                    self.assertEqual(session.images[serial], raw)
                session.change(serial, field, "0")
                for bad in ("-1", "999", "01", ""):
                    with self.assertRaises(ValueError):
                        session.change(serial, field, bad)
            self.assertEqual(set(session.converter_previews[serial].values()), {"0"})
        with self.assertRaises(ValueError):
            FixtureSession({"CLA001": raw}).change("CLA001", "output-mode-preview-input", "1")

    def test_native_geometry_label_discrepancy_is_recorded(self):
        tables = json.loads(EVIDENCE.read_text())["refresh"]["geometry_tables"]
        self.assertTrue(all(row["label_matches"] for row in tables["full"]))
        self.assertEqual([i for i, row in enumerate(tables["compact"]) if not row["label_matches"]], [53])
        self.assertEqual(tables["compact"][53]["width"], 2048)

    def test_input_aspect_changes_local_geometry_and_restores_register(self):
        raw = bytearray(512)
        raw[:2] = b"GW"
        raw[0x25] = 0x80
        session = FixtureSession({"KPA001": bytes(raw)})
        session.change("KPA001", "output-mode-preview-input", "7")

        def rectangle():
            return session.status()["devices"][0]["configuration"]["converter_preview"]["input_rectangle"]

        self.assertEqual(rectangle(), {"left": 0, "top": 0, "right_inclusive": 1919,
                                       "bottom_inclusive": 1079})
        session.change("KPA001", "input-image-aspect", "1")
        self.assertEqual(session.images["KPA001"][0x25], 0x81)
        self.assertEqual(rectangle(), {"left": 240, "top": 0, "right_inclusive": 1679,
                                       "bottom_inclusive": 1079})
        session.change("KPA001", "input-image-aspect", "0")
        self.assertEqual(session.images["KPA001"], bytes(raw))

    def test_unknown_aspect_is_unavailable(self):
        mode = {"width": 720, "height": 480, "aspect": [4, 3]}
        self.assertIsNone(input_rectangle(mode, 31, [[1, 1]]))
        self.assertIsNone(input_rectangle(mode, -1, [[1, 1]]))

    def test_preview_svg_endpoint_is_read_only_and_model_gated(self):
        raw = b"GW" + bytes(510)
        session = FixtureSession({"KPA001": raw, "MQD001": raw})
        handler_type = handler_for(session)

        def get(path):
            handler = handler_type.__new__(handler_type)
            handler.path, handler.wfile = path, io.BytesIO()
            status, headers = [], {}
            handler.send_response = status.append
            handler.send_header = headers.__setitem__
            handler.end_headers = lambda: None
            handler.do_GET()
            return status[0], headers, handler.wfile.getvalue()

        status, headers, body = get("/api/ucp/fixture/preview/KPA001.svg")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "image/svg+xml; charset=utf-8")
        self.assertEqual(ET.fromstring(body).tag, "{http://www.w3.org/2000/svg}svg")
        self.assertEqual(get("/api/ucp/fixture/preview/MQD001.svg")[0], 404)
        self.assertEqual(get("/api/ucp/fixture/preview/MISSING.svg")[0], 404)
        self.assertEqual(session.images["KPA001"], raw)

    def test_fill_alignment_and_restore(self):
        raw = bytearray(512)
        raw[:2] = b"GW"
        raw[0x25] = 1
        session = FixtureSession({"KPA001": bytes(raw)})
        session.change("KPA001", "output-mode-preview-input", "7")
        session.change("KPA001", "output-mode-preview-output", "6")

        def preview():
            return session.status()["devices"][0]["configuration"]["converter_preview"]

        session.change("KPA001", "output-image-aspect", "1")
        self.assertEqual(preview()["source_rectangle"],
                         {"left": 240, "top": 135, "right_inclusive": 1679, "bottom_inclusive": 944})
        self.assertEqual(preview()["output_rectangle"],
                         {"left": 0, "top": -120, "right_inclusive": 1279, "bottom_inclusive": 839})
        session.change("KPA001", "output-image-aspect", "2")
        self.assertEqual(preview()["source_rectangle"]["top"], 0)
        self.assertEqual(preview()["output_rectangle"]["top"], 0)
        session.change("KPA001", "output-image-aspect", "3")
        self.assertEqual(preview()["source_rectangle"]["top"], 270)
        self.assertEqual(preview()["output_rectangle"]["top"], -240)
        svg = ET.fromstring(preview()["svg"])
        self.assertEqual(svg.attrib["viewBox"], "0 0 900 220")
        ns = {"s": "http://www.w3.org/2000/svg"}
        mapped = [node for node in svg.findall(".//s:svg", ns) if node.get("y") == "-240"]
        self.assertEqual(len(mapped), 1)
        self.assertEqual(mapped[0].get("viewBox"), "480 270 1440 810")
        self.assertEqual(mapped[0].get("overflow"), "hidden")
        session.change("KPA001", "output-image-aspect", "0")
        self.assertEqual(session.images["KPA001"], bytes(raw))

    @unittest.skipUnless(BINARY.exists() and platform.system() == "Darwin"
                         and platform.machine() == "arm64" and shutil.which("xcrun"),
                         "requires pinned UCP and Apple Silicon toolchain")
    def test_native_all_rectangles(self):
        recorded = json.loads((ROOT / "docs/evidence/ucp306-kpa-rectangles-check-v1.json").read_text())
        self.assertEqual(check(BINARY, EVIDENCE, rectangles=True), recorded)

    @unittest.skipUnless(BINARY.exists() and platform.system() == "Darwin"
                         and platform.machine() == "arm64" and shutil.which("xcrun"),
                         "requires pinned UCP and Apple Silicon toolchain")
    def test_native_input_geometry(self):
        recorded = json.loads((ROOT / "docs/evidence/ucp306-kpa-input-geometry-check-v1.json").read_text())
        self.assertEqual(check(BINARY, EVIDENCE), recorded)

    def test_packaged_evidence_matches(self):
        self.assertEqual(json.loads((ROOT / "src/decimator_net/kpa_preview.json").read_text()),
                         json.loads(EVIDENCE.read_text()))

    @unittest.skipUnless(BINARY.exists() and shutil.which("xcrun"), "requires pinned UCP and llvm-objdump")
    def test_native_constructor_reproduction(self):
        self.assertEqual(build(BINARY), json.loads(EVIDENCE.read_text()))
