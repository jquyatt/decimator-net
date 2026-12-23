"""Browser-facing fixture API and read-only fleet discovery regression."""
import json
import threading
import unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from decimator_net import fleet
from decimator_net.cli import poll, main as cli_main
from decimctl.protocol import VFA_Registers
import decimctl
from contextlib import redirect_stderr
from io import StringIO
from decimator_net.ucp_fixture import FixtureSession, display_catalog
from decimator_net.ucp_web import fixture_status
from decimator_net.web import SnapshotStore, handler_for

def image():
    raw=bytearray(b"GW"+bytes(510))
    raw[0x7c]=0xa6
    return bytes(raw)

class UcpWebTests(unittest.TestCase):
    def test_dmon_special_setters_not_reachable_from_live_gateway(self):
        # The pinned driver also exposes a lower-level Python Device helper.
        # Generic b77 HTTP and CLI paths must not expose it for hardware writes.
        special = ("AM_Combination", "AM_YellowStart", "AM_GreenStart", "AM_Left1",
                   "AM_Right1", "UMDs_All_Enable", "MV_HFlip1", "MV_VFlip1",
                   "MV_HFlip_All_Enable", "MV_VFlip_All_Enable")
        reg = VFA_Registers.from_buffer_copy(image())
        with patch.object(decimctl, "Device", side_effect=AssertionError("USB opened")) as driver:
            store = SnapshotStore()
            for field in special:
                self.assertFalse(hasattr(reg, field), field)
                with self.assertRaises(ValueError):
                    store.change_ucp_fixture("MQD001", field, "1")
            for route in ("/api/hx/audio-meters", "/api/lx/output-mode", "/api/hx/hdmi-output-source"):
                with self.assertRaises(ValueError):
                    store.apply_control(route, "MQD001", 1)
            with redirect_stderr(StringIO()):
                for argv in (["--fleet-set", "MQD001", "meter-combination", "bar"],
                             ["--control-testable", "MQD001"]):
                    with self.assertRaises(SystemExit) as rejected:
                        cli_main(argv)
                    self.assertEqual(rejected.exception.code, 2)
            driver.assert_not_called()

    def test_catalog_all_prefixes(self):
        self.assertEqual(set(fleet.MODELS), set(display_catalog()))
        session=FixtureSession({p+"001":image() for p in fleet.MODELS})
        devices=fixture_status(session)["devices"]
        self.assertEqual(len(devices), len(fleet.MODELS))
        for d in devices:
            with self.subTest(prefix=d["serial"][:3]):
                p=d["serial"][:3]; panel=d["web_ucp"]
                self.assertEqual(panel["mode"], "fixture")
                self.assertTrue(set(e["tab"] for e in display_catalog()[p].values())<=set(panel["tabs"]))
                self.assertEqual({r["field"] for r in panel["rows"] if r.get("editable")},
                    {r["field"] for r in d["configuration"]["ucp_controls"] if r.get("editable") and r.get("fixture_testable")})
                self.assertTrue(all(not r["editable"] for r in panel["rows"] if r.get("unavailable")))
    def test_expanded_poll_reads_once_per_device_and_preserves_legacy(self):
        devices=[(b"Decimator",b"MD-HX",b"CLD001"),
                 (b"Decimator",b"DMON-QUAD",b"MQD001"),
                 (b"Decimator",b"MD-QUAD 3",b"MQC001")]
        raw=image()
        def fake(serial, description):
            return {"serial":serial, "model":fleet.MODELS[serial[:3]],"status":"read","raw_registers_hex":raw.hex(),"register_version":"0.0"}
        with patch("decimator_net.cli.decimctl.list_devices",return_value=devices) as ls, patch(
            "decimator_net.cli.read_device",return_value={"serial":"CLD001","model":"MD-HX","online":True}) as legacy, patch(
            "decimator_net.fleet.read_fleet_device",side_effect=fake) as read:
            snapshot=poll({},expanded=True)
            ls.assert_called_once(); legacy.assert_called_once_with("CLD001","MD-HX")
            self.assertEqual(read.call_count,2)
        self.assertEqual(len(snapshot["devices"]),3)
        for d in snapshot["devices"]:
            if d["serial"].startswith("MQ"):
                self.assertTrue(d["online"])
                self.assertEqual(d["web_ucp"]["mode"],"read-only")
                self.assertFalse(any(r["editable"] for r in d["web_ucp"]["rows"]))
                self.assertFalse(any(r["editable"] for r in d["configuration"]["ucp_controls"]))
    def test_same_origin_fixture_control_restore_and_live_rejection(self):
        session=FixtureSession({"MQD001":image()})
        store=SnapshotStore(ucp_session=session);store.refresh()
        with ThreadingHTTPServer(("127.0.0.1",0),handler_for(store)) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            base=f"http://127.0.0.1:{server.server_port}"
            try:
                row=next(r for r in store.get()["devices"][0]["web_ucp"]["rows"] if r["editable"] and r["options"] and len(r["options"])>1)
                changed=next(o["value"] for o in row["options"] if o["value"]!=row["value"])
                def update(value,origin=base):
                    body=json.dumps({"serial":"MQD001","field":row["field"],"value":value}).encode()
                    return urlopen(Request(base+"/api/ucp/fixture/control",data=body,headers={"Content-Type":"application/json","Origin":origin}))
                with self.assertRaises(HTTPError) as error: update(changed,"http://other.example")
                self.assertEqual(error.exception.code,403)
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(base+"/api/status",headers={"Host":"example.com"}))
                self.assertEqual(error.exception.code,403)
                with update(changed) as r: self.assertEqual(json.load(r)["value"],changed)
                self.assertNotEqual(session.images["MQD001"],image())
                with update(row["value"]) as r: self.assertEqual(json.load(r)["value"],row["value"])
                self.assertEqual(session.images["MQD001"],image())
                with urlopen(base+"/") as r:
                    page=r.read()
                    self.assertIn(b"/ucp-web.js",page)
                    self.assertIn(b"connection-indicator",page)
                with urlopen(base+"/connection-status.js") as r: self.assertIn(b"USB library missing",r.read())
                with urlopen(base+"/ucp-web.js") as r: self.assertIn(b"OFFLINE FIXTURE",r.read())
                with self.assertRaises(ValueError): SnapshotStore().change_ucp_fixture("MQD001",row["field"],changed)
                with self.assertRaises(ValueError): SnapshotStore().apply_control("/api/hx/hdmi-output-source","MQD001",1)
            finally:
                server.shutdown();thread.join()
