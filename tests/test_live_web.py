"""Actual b78 HTTP endpoint under fake FTDI only; no hardware is needed."""
import json
import threading
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from decimator_net import fleet
from decimator_net.fixture import FixtureBackend
from decimator_net.web import SnapshotStore, handler_for, main
from decimator_net.live_control import LiveControlError

def image():
    raw = bytearray(b"GW" + bytes(510))
    raw[3], raw[5] = 1, 2
    raw[0x7c] = 0xa6
    return bytes(raw)

class HardwareBetaWebTests(unittest.TestCase):
    def setUp(self):
        self.fake = FixtureBackend("MQD001", image())
        for name, value in (("Device", self.fake.Device),("list_devices",self.fake.list_devices)):
            p=patch.object(fleet.decimctl,name,value)
            p.start(); self.addCleanup(p.stop)

    def test_http_compare_set_restore_origin_serial_and_version(self):
        store=SnapshotStore(hardware_beta_serial="MQD001");store.refresh()
        with ThreadingHTTPServer(("127.0.0.1",0),handler_for(store)) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            base=f"http://127.0.0.1:{server.server_port}"
            def go(**kw):
                payload={"serial":"MQD001","field":"meter-combination","baseline":"bar-and-float","value":"bar","register_version":"1.2"}
                headers={"Content-Type":"application/json"}
                if "origin" in kw:headers["Origin"]=kw.pop("origin")
                if "host" in kw:headers["Host"]=kw.pop("host")
                payload.update(kw)
                return json.load(urlopen(Request(base+"/api/ucp/live/control",data=json.dumps(payload).encode(),headers=headers)))
            try:
                self.assertTrue(store.get()["hardware_beta"])
                self.assertTrue(store.get()["devices"][0]["configuration"]["ucp_live"])
                with self.assertRaises(HTTPError) as exc:go(origin="http://other.example")
                self.assertEqual(exc.exception.code,403)
                with self.assertRaises(HTTPError) as exc:go(host="example.com")
                self.assertEqual(exc.exception.code,403)
                for kw in ({"serial":"MQD002"},{"baseline":"bar"},{"register_version":"1.3"},{"field":"auto-save"},{"value":"bogus"}):
                    with self.subTest(kw=kw), self.assertRaises(HTTPError):go(**kw)
                self.assertEqual(self.fake.writes,[])
                self.assertEqual(go()["value"],"bar")
                self.assertEqual(store.get()["hardware_beta_pending"],{"meter-combination":"bar-and-float"})
                self.assertNotEqual(bytes(self.fake.raw),image())
                self.assertEqual(store.get()["last_live_report"]["readback"],"bar")
                self.assertEqual(go(value="bar-and-float",baseline="bar")["restore_status"],"operator_restored_field")
                self.assertEqual(store.get()["hardware_beta_pending"],{})
                self.assertEqual(bytes(self.fake.raw),image())
            finally:
                server.shutdown();thread.join()

    def test_failed_rollback_blocks_remaining_writes(self):
        store=SnapshotStore(hardware_beta_serial="MQD001");store.refresh()
        with patch("decimator_net.live_control.change_live",side_effect=LiveControlError("mock failure",{"restore_status":"failed_verification"})) as write:
            with self.assertRaises(LiveControlError):
                store.change_ucp_live("MQD001","meter-combination","bar-and-float","bar","1.2")
            self.assertTrue(store.live_hold)
            self.assertFalse(store.get()["devices"][0]["configuration"]["ucp_live"])
            self.assertFalse(any(r.get("editable") for r in store.get()["devices"][0]["web_ucp"]["rows"]))
            with self.assertRaisesRegex(ValueError,"held"):
                store.change_ucp_live("MQD001","meter-combination","bar-and-float","bar","1.2")
            write.assert_called_once()

    def test_concurrent_poll_cannot_open_usb_during_change(self):
        store=SnapshotStore(hardware_beta_serial="MQD001");store.refresh()
        from decimator_net.live_control import change_live
        entered=threading.Event(); release=threading.Event(); polled=threading.Event()
        def wait_write(*args):
            entered.set()
            self.assertTrue(release.wait(3))
            return change_live(*args)
        def poller():
            store.refresh();polled.set()
        errors=[]
        def writer():
            try:store.change_ucp_live("MQD001","meter-combination","bar-and-float","bar","1.2")
            except Exception as exc:errors.append(exc)
        with patch("decimator_net.live_control.change_live",side_effect=wait_write):
            w=threading.Thread(target=writer);w.start()
            self.assertTrue(entered.wait(3))
            p=threading.Thread(target=poller);p.start()
            self.assertFalse(polled.wait(.1));release.set();w.join(3);p.join(3)
            self.assertFalse(errors)
            self.assertTrue(polled.is_set())
        store.change_ucp_live("MQD001","meter-combination","bar","bar-and-float","1.2")
        self.assertEqual(bytes(self.fake.raw),image())

    def test_mode_rejects_fixtures_and_default_route(self):
        with self.assertRaises(ValueError):SnapshotStore(ucp_session=object(), hardware_beta_serial="MQD001")
        with self.assertRaises(ValueError):SnapshotStore().change_ucp_live("MQD001","output","multiview","1","1.2")
        for args in (["--hardware-beta","MQD001","--fixture","fake.json"],["--hardware-beta","bad serial"]):
            with self.assertRaises(SystemExit):main(args)
        self.assertEqual(self.fake.writes,[])

if __name__=="__main__":
    unittest.main()
