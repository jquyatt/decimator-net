import json
from pathlib import Path
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import unittest
from unittest.mock import patch

from decimator_net.profiles import export_profile
from decimator_net.web import SnapshotStore, handler_for, validate_api_binding


class WebPanelTests(unittest.TestCase):
    def test_api_token_protects_reads_and_writes_and_allows_authenticated_cors(self):
        fixture = Path(__file__).with_name("fixtures") / "status.json"
        store = SnapshotStore(fixture)
        store.refresh()
        token = "a" * 32
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(store, token))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            for headers in ({}, {"Authorization": "Bearer " + "b" * 32}):
                request = Request(base + "/api/status", headers=headers)
                with self.assertRaises(HTTPError) as rejected:
                    urlopen(request)
                self.assertEqual(rejected.exception.code, 401)
                rejected.exception.close()

            request = Request(base + "/api/hx/hdmi-output-source",
                              json.dumps({"serial": "CLD001", "source": 1}).encode(),
                              {"Content-Type": "application/json"}, method="POST")
            with patch.object(store, "apply_control") as write:
                with self.assertRaises(HTTPError) as rejected:
                    urlopen(request)
                self.assertEqual(rejected.exception.code, 401)
                rejected.exception.close()
                write.assert_not_called()

            request = Request(base + "/api/status", headers={"Authorization": f"Bearer {token}"})
            with urlopen(request) as response:
                self.assertEqual(len(json.load(response)["devices"]), 2)
                self.assertEqual(response.headers["Access-Control-Allow-Origin"], "*")

            request = Request(base + "/api/hx/hdmi-output-source", method="OPTIONS",
                              headers={"Origin": "http://companion.example",
                                       "Access-Control-Request-Method": "POST",
                                       "Access-Control-Request-Headers": "authorization,content-type"})
            with urlopen(request) as response:
                self.assertEqual(response.status, 204)
                self.assertIn("Authorization", response.headers["Access-Control-Allow-Headers"])

            body = json.dumps({"serial": "CLD001", "source": 1}).encode()
            request = Request(base + "/api/hx/hdmi-output-source", body,
                              {"Authorization": f"Bearer {token}",
                               "Content-Type": "application/json", "Origin": "http://companion.example"},
                              method="POST")
            with patch.object(store, "apply_control", return_value={"serial": "CLD001"}) as write:
                with urlopen(request) as response:
                    self.assertEqual(json.load(response)["serial"], "CLD001")
                write.assert_called_once_with("/api/hx/hdmi-output-source", "CLD001", 1)

            with urlopen(base + "/") as response:
                self.assertIn(b"Network access passphrase", response.read())
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_api_binding_accepts_user_chosen_passphrase_strength(self):
        validate_api_binding("127.0.0.1", None)
        validate_api_binding("localhost", "short")
        validate_api_binding("0.0.0.0", "short")
        with self.assertRaisesRegex(ValueError, "required"):
            validate_api_binding("0.0.0.0", None)

    def test_observed_post_reset_profile_replays_through_mapped_controls(self):
        root = Path(__file__).parents[1]
        evidence = json.loads(
            (root / "docs/evidence/hx-load-defaults-2026-11-14.json").read_text()
        )["post_reset"]
        profile = json.loads(
            (root / "docs/profiles/md-hx-post-load-defaults-2026-11-14.json").read_text()
        )
        bundled = json.loads(
            (root / "src/decimator_net/static/md-hx-observed-defaults.json").read_text()
        )
        self.assertEqual(bundled, profile)
        expected = export_profile({
            "model": evidence["model"],
            "serial": evidence["serial"],
            "configuration": evidence["configuration"],
        })
        expected["name"] = profile["name"]
        self.assertEqual(profile, expected)

        store = SnapshotStore()
        store.snapshot = {"devices": [evidence]}
        with patch.object(store, "apply_control", return_value={"serial": evidence["serial"]}) as write:
            result, status = store.apply_profile(evidence["serial"], profile)

        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["applied"]), 77)
        self.assertEqual(write.call_count, 77)

    def test_observed_lx_defaults_profile_is_bundled_and_replays(self):
        root = Path(__file__).parents[1]
        evidence = json.loads(
            (root / "docs/evidence/lx-post-load-defaults-2026-11-18.json").read_text()
        )
        profile = json.loads(
            (root / "docs/profiles/md-lx-post-load-defaults-2026-11-18.json").read_text()
        )
        bundled = json.loads(
            (root / "src/decimator_net/static/md-lx-observed-defaults.json").read_text()
        )
        expected = dict(evidence)
        expected["name"] = profile["name"]
        self.assertEqual(profile, expected)
        self.assertEqual(bundled, profile)

        store = SnapshotStore()
        store.snapshot = {"devices": [{"model": "MD-LX", "serial": "LXA001", "online": True}]}
        with patch.object(store, "apply_control", return_value={"serial": "LXA001"}) as write:
            result, status = store.apply_profile("LXA001", profile)

        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        self.assertEqual(result["applied"], [{"control": "/api/lx/output-mode", "ok": True}])
        write.assert_called_once_with("/api/lx/output-mode", "LXA001", 0)

    def test_malformed_later_profile_step_prevents_all_writes(self):
        store = SnapshotStore()
        serial = "CLD001"
        store.snapshot = {"devices": [{"model": "MD-HX", "serial": serial, "online": True}]}
        profile = {
            "format": "decimator-net-profile",
            "version": 1,
            "model": "MD-HX",
            "steps": [
                {"control": "/api/hx/umd-enabled", "payload": {"enabled": 1}},
                {"control": "/api/hx/audio-pair", "payload": {"output": "hdmi", "pair": []}},
            ],
        }
        with patch.object(store, "apply_control") as write:
            with self.assertRaisesRegex(ValueError, "audio pair must be an integer"):
                store.apply_profile(serial, profile)
            write.assert_not_called()

    def test_serves_fixture_status_and_packaged_page(self):
        fixture = Path(__file__).with_name("fixtures") / "status.json"
        store = SnapshotStore(fixture)
        store.refresh()
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(store))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with urlopen(base + "/api/status") as response:
                data = json.load(response)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual([item["model"] for item in data["devices"]],
                             ["MD-HX", "MD-LX"])
            with urlopen(base + "/") as response:
                page = response.read()
                self.assertIn(b"decimator-net", page)
                self.assertIn(b"UNOFFICIAL PROJECT", page)
                self.assertNotIn(b"www.decimator.com", page)
            with urlopen(base + "/md-hx-observed-defaults.json") as response:
                self.assertEqual(response.headers["Content-Type"], "application/json; charset=utf-8")
                profile = json.load(response)
                self.assertEqual(profile["model"], "MD-HX")
                self.assertEqual(len(profile["steps"]), 77)
            with urlopen(base + "/md-lx-observed-defaults.json") as response:
                self.assertEqual(response.headers["Content-Type"], "application/json; charset=utf-8")
                profile = json.load(response)
                self.assertEqual(profile["model"], "MD-LX")
                self.assertEqual(profile["steps"], [{"control": "/api/lx/output-mode", "payload": {"mode": 0}}])
            request = Request(base + "/api/lx/output-mode",
                              json.dumps({"serial": "LXA001", "mode": 3}).encode(),
                              {"Content-Type": "application/json"}, method="POST")
            with self.assertRaises(HTTPError) as rejected:
                urlopen(request)
            self.assertEqual(rejected.exception.code, 400)
            self.assertEqual(json.load(rejected.exception)["error"],
                             "fixture preview cannot write to hardware")
            rejected.exception.close()
            with patch.object(store, "apply_control", return_value={"serial": "CLD001"}) as write:
                request = Request(base + "/api/hx/hdmi-output-source",
                                  json.dumps({"serial": "CLD001", "source": 1}).encode(),
                                  {"Content-Type": "application/json"}, method="POST")
                with urlopen(request) as response:
                    self.assertEqual(json.load(response)["serial"], "CLD001")
                write.assert_called_once_with("/api/hx/hdmi-output-source", "CLD001", 1)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
