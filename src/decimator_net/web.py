"""Local Decimator USB web panel with verified control writes."""

import argparse
import base64
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
import re
from pathlib import Path
import threading
import time
from urllib.parse import parse_qs, urlsplit

from .cli import poll, utc_now
from .compat import apply_decimctl_04_fixes
from .control import set_hx_safe_title_horizontal_start
from .control import set_hx_safe_title_horizontal_end
from .control import set_hx_safe_title_vertical_start
from .control import set_hx_safe_title_vertical_end
from .control import set_hx_graticule_16_9_lb_on_4_3, set_hx_graticule_4_3_pb_on_16_9, set_hx_graticule_anamorphic
from .control import set_hx_1080i_as_psf, set_hx_audio_meter, set_hx_audio_pair, set_hx_auto_save, set_hx_centre_cross_graticule, set_hx_centre_cross_graticule_color, set_hx_flip, set_hx_hdmi_output_source, set_hx_hdmi_output_type, set_hx_horizontal_filter, set_hx_input_format_background, set_hx_input_format_foreground, set_hx_input_format_overlay, set_hx_input_image_aspect, set_hx_lcd_off_time, set_hx_motion_detect_level, set_hx_no_signal_color, set_hx_output_1_loop, set_hx_output_3g_b, set_hx_output_image_aspect, set_hx_outside_safe_action_graticule_color, set_hx_overlay_target, set_hx_return_to_status_time, set_hx_safe_action_graticule, set_hx_safe_action_graticule_color, set_hx_safe_action_horizontal_end, set_hx_safe_action_horizontal_start, set_hx_safe_action_vertical_end, set_hx_safe_action_vertical_start, set_hx_safe_title_graticule, set_hx_safe_title_graticule_color, set_hx_sdi_output_source, set_hx_scaler_output_format, set_hx_scaler_reference, set_hx_scaler_source, set_hx_sd_input_aspect, set_hx_sd_output_aspect, set_hx_test_audio, set_hx_tpg_enabled, set_hx_tpg_pattern, set_hx_umd_background, set_hx_umd_enabled, set_hx_umd_foreground, set_hx_umd_text, set_lx_output_mode
from .profiles import export_profile


STATIC = Path(__file__).with_name("static")
MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml",
        ".json": "application/json; charset=utf-8"}


class SnapshotStore:
    def __init__(self, fixture=None, ucp_session=None, hardware_beta_serial=None):
        if hardware_beta_serial and (fixture or ucp_session):
            raise ValueError("hardware beta and simulation are mutually exclusive")
        self.hardware_beta_serial = hardware_beta_serial
        self.last_live_report = None
        self.live_hold = False
        self.live_pending = {}
        self.fixture = fixture
        self.ucp_session = ucp_session
        self.lock = threading.Lock()
        self.usb_lock = threading.RLock()
        self.known = {}
        self.snapshot = {"sampled_at": utc_now(), "discovery_error": None, "devices": []}

    def refresh(self):
        with self.usb_lock:
            if self.ucp_session:
                from .ucp_web import fixture_status
                snapshot = fixture_status(self.ucp_session)
            elif self.fixture:
                snapshot = json.loads(self.fixture.read_text(encoding="utf-8"))
            else:
                with self.lock:
                    known = dict(self.known)
                snapshot = poll(known, expanded=True, hardware_beta_serial=self.hardware_beta_serial) if self.hardware_beta_serial else poll(known, expanded=True)
            snapshot["source"] = "ucp-offline-fixture" if self.ucp_session else "fixture" if self.fixture else "usb"
            if self.hardware_beta_serial:
                snapshot["hardware_beta"] = True
                snapshot["hardware_beta_serial"] = self.hardware_beta_serial
                snapshot["last_live_report"] = self.last_live_report
                snapshot["hardware_beta_hold"] = self.live_hold
                snapshot["hardware_beta_pending"] = dict(self.live_pending)
                if self.live_hold:
                    for device in snapshot["devices"]:
                        if device["serial"] != self.hardware_beta_serial:
                            continue
                        config = device.get("configuration") or {}
                        config["ucp_live"] = False
                        for row in config.get("ucp_controls", []):
                            row.update(editable=False, live_testable=False, live_block_reason="write/readback failure hold; inspect hardware before restarting")
                        from .ucp_web import web_panel
                        device["web_ucp"] = web_panel(device)
            with self.lock:
                self.snapshot = snapshot
                self.known = {device["serial"]: device for device in snapshot["devices"]}

    def get(self):
        with self.lock:
            return self.snapshot

    def change_ucp_fixture(self, serial, field, value):
        if not self.ucp_session:
            raise ValueError("UCP controls can only be changed in explicit offline fixture mode")
        with self.usb_lock:
            result = self.ucp_session.change(serial, field, value)
            self.refresh()
            return result

    def change_ucp_live(self, serial, field, baseline, value, register_version):
        if (not self.hardware_beta_serial or self.fixture or self.ucp_session
                or serial != self.hardware_beta_serial):
            raise ValueError("hardware beta is not enabled for this serial")
        if not all(isinstance(x, str) and len(x) <= 128
                   for x in (serial, field, baseline, value, register_version)):
            raise ValueError("serial, field, baseline, value and register_version must be strings")
        from .live_control import change_live, LiveControlError
        with self.usb_lock:
            if self.live_hold:
                raise ValueError("hardware beta is held after unverified rollback; inspect hardware before restarting")
            device = next((d for d in self.get()["devices"] if d["serial"] == serial), None)
            if not device or not device.get("online") or device.get("register_version") != register_version:
                raise ValueError("device unavailable or register version changed; refresh first")
            row = next((r for r in device.get("configuration", {}).get("ucp_controls", [])
                        if r["field"] == field and r.get("live_testable") and r.get("editable")), None)
            if not row or row["value"] != baseline:
                raise ValueError("control is not enabled or baseline is stale; refresh first")
            try:
                report = change_live(serial, field, baseline, value, register_version)
                if report.get("changed"):
                    original = self.live_pending.setdefault(field, baseline)
                    if report["value"] == original:
                        self.live_pending.pop(field, None)
                        report["restore_status"] = "operator_restored_field"
                    else:
                        report["original_baseline"] = original
                self.last_live_report = report
                return report
            except LiveControlError as exc:
                self.last_live_report = exc.report
                if exc.report.get("restore_status") in {"unverified_readback", "failed_verification", "failed_or_unsafe"}:
                    self.live_hold = True
                raise
            finally:
                try:
                    self.refresh()
                except Exception as exc:
                    with self.lock:
                        self.snapshot = dict(self.snapshot, discovery_error=str(exc),
                            last_live_report=self.last_live_report,
                            devices=[dict(d, online=False) for d in self.snapshot["devices"]])

    def export_profile(self, serial):
        device = next((item for item in self.get().get("devices", []) if item.get("serial") == serial), None)
        if not device or not device.get("online"):
            raise ValueError("selected device is not online")
        return export_profile(device)

    def apply_control(self, path, serial, value):
        if self.fixture or self.ucp_session:
            raise ValueError("fixture preview cannot write to hardware")
        if self.hardware_beta_serial == serial:
            raise ValueError("legacy writes disabled for the serial selected for mapped hardware beta")
        if ((path.startswith("/api/hx/") and serial[:3] not in {"CLD", "CLE"})
                or (path.startswith("/api/lx/") and serial[:3] not in {"LXA", "LXB", "LXC", "LXD"})):
            raise ValueError("legacy controls are not available for this model")
        actions = {
            "/api/lx/output-mode": set_lx_output_mode,
            "/api/hx/hdmi-output-source": set_hx_hdmi_output_source,
            "/api/hx/hdmi-output-type": set_hx_hdmi_output_type,
            "/api/hx/sdi-output-source": set_hx_sdi_output_source,
            "/api/hx/output-3g-b": set_hx_output_3g_b,
            "/api/hx/output-1-loop": set_hx_output_1_loop,
            "/api/hx/1080i-as-psf": set_hx_1080i_as_psf,
            "/api/hx/scaler-output-format": set_hx_scaler_output_format,
            "/api/hx/scaler-source": set_hx_scaler_source,
            "/api/hx/scaler-reference": set_hx_scaler_reference,
            "/api/hx/tpg-enabled": set_hx_tpg_enabled,
            "/api/hx/tpg-pattern": set_hx_tpg_pattern,
            "/api/hx/overlay-target": set_hx_overlay_target,
            "/api/hx/audio-meters": lambda serial, value: set_hx_audio_meter(serial, value["field"], value["value"]),
            "/api/hx/test-audio": lambda serial, value: set_hx_test_audio(serial, value[0], value[1]),
            "/api/hx/audio-pair": lambda serial, value: set_hx_audio_pair(serial, value["output"], value["pair"], value["code"]),
            "/api/hx/no-signal-foreground": lambda serial, code: set_hx_no_signal_color(serial, "foreground", code),
            "/api/hx/no-signal-background": lambda serial, code: set_hx_no_signal_color(serial, "background", code),
            "/api/hx/auto-save": set_hx_auto_save,
            "/api/hx/lcd-off-time": set_hx_lcd_off_time,
            "/api/hx/return-to-status-time": set_hx_return_to_status_time,
            "/api/hx/aspect-sd-in": set_hx_sd_input_aspect,
            "/api/hx/aspect-sd-out": set_hx_sd_output_aspect,
            "/api/hx/aspect-image-in": set_hx_input_image_aspect,
            "/api/hx/aspect-image-out": set_hx_output_image_aspect,
            "/api/hx/graticules/safe-action": set_hx_safe_action_graticule,
            "/api/hx/graticules/16-9-lb-on-4-3": set_hx_graticule_16_9_lb_on_4_3,
            "/api/hx/graticules/4-3-pb-on-16-9": set_hx_graticule_4_3_pb_on_16_9,
            "/api/hx/graticules/anamorphic": set_hx_graticule_anamorphic,
            "/api/hx/graticules/safe-title": set_hx_safe_title_graticule,
            "/api/hx/graticules/centre-cross": set_hx_centre_cross_graticule,
            "/api/hx/graticules/safe-action-color": set_hx_safe_action_graticule_color,
            "/api/hx/graticules/safe-title-color": set_hx_safe_title_graticule_color,
            "/api/hx/graticules/centre-cross-color": set_hx_centre_cross_graticule_color,
            "/api/hx/graticules/outside-safe-action-color": set_hx_outside_safe_action_graticule_color,
            "/api/hx/graticules/sa-vert-start": set_hx_safe_action_vertical_start,
            "/api/hx/graticules/sa-horz-start": set_hx_safe_action_horizontal_start,
            "/api/hx/graticules/sa-horz-end": set_hx_safe_action_horizontal_end,
            "/api/hx/graticules/sa-vert-end": set_hx_safe_action_vertical_end,
            "/api/hx/graticules/st-horz-start": set_hx_safe_title_horizontal_start,
            "/api/hx/graticules/st-horz-end": set_hx_safe_title_horizontal_end,
            "/api/hx/graticules/st-vert-start": set_hx_safe_title_vertical_start,
            "/api/hx/graticules/st-vert-end": set_hx_safe_title_vertical_end,
            "/api/hx/umd-enabled": set_hx_umd_enabled,
            "/api/hx/umd-text": set_hx_umd_text,
            "/api/hx/umd-foreground": set_hx_umd_foreground,
            "/api/hx/umd-background": set_hx_umd_background,
            "/api/hx/input-format-overlay": set_hx_input_format_overlay,
            "/api/hx/input-format-foreground": set_hx_input_format_foreground,
            "/api/hx/input-format-background": set_hx_input_format_background,
            "/api/hx/horizontal-flip": lambda serial, enabled: set_hx_flip(serial, "horizontal", enabled),
            "/api/hx/vertical-flip": lambda serial, enabled: set_hx_flip(serial, "vertical", enabled),
            "/api/hx/horizontal-filter": set_hx_horizontal_filter,
            "/api/hx/motion-detect-level": set_hx_motion_detect_level,
        }
        with self.usb_lock:
            result = actions[path](serial, value)
            with self.lock:
                devices = [result if d["serial"] == serial else d for d in self.snapshot["devices"]]
                self.snapshot = dict(self.snapshot, sampled_at=utc_now(), devices=devices)
                self.known[serial] = result
        return result

    def apply_profile(self, serial, profile):
        if self.fixture or self.ucp_session:
            raise ValueError("fixture preview cannot write to hardware")
        if self.hardware_beta_serial == serial:
            raise ValueError("profiles unavailable for the serial selected for mapped hardware beta")
        if (not isinstance(profile, dict) or profile.get("format") != "decimator-net-profile"
                or type(profile.get("version")) is not int or profile["version"] != 1):
            raise ValueError("unsupported configuration profile format or version")
        model = profile.get("model")
        if model not in ("MD-HX", "MD-LX"):
            raise ValueError("profile model must be MD-HX or MD-LX")
        snapshot = self.get()
        device = next((item for item in snapshot.get("devices", []) if item.get("serial") == serial), None)
        if not device or not device.get("online"):
            raise ValueError("selected device is not online")
        if device.get("model") != model:
            raise ValueError(f"profile model {model} does not match selected {device.get('model')}")
        steps = profile.get("steps")
        if not isinstance(steps, list) or not steps or len(steps) > 128:
            raise ValueError("profile steps must contain 1 to 128 controls")

        allowed_paths = {
            "/api/lx/output-mode", "/api/hx/hdmi-output-source", "/api/hx/hdmi-output-type",
            "/api/hx/sdi-output-source", "/api/hx/output-3g-b", "/api/hx/output-1-loop",
            "/api/hx/1080i-as-psf", "/api/hx/scaler-output-format", "/api/hx/scaler-source",
            "/api/hx/scaler-reference", "/api/hx/tpg-enabled", "/api/hx/tpg-pattern",
            "/api/hx/overlay-target", "/api/hx/audio-meters", "/api/hx/test-audio",
            "/api/hx/audio-pair", "/api/hx/no-signal-foreground", "/api/hx/no-signal-background",
            "/api/hx/auto-save", "/api/hx/lcd-off-time", "/api/hx/return-to-status-time",
            "/api/hx/aspect-sd-in", "/api/hx/aspect-sd-out", "/api/hx/aspect-image-in",
            "/api/hx/aspect-image-out", "/api/hx/graticules/safe-action",
            "/api/hx/graticules/16-9-lb-on-4-3", "/api/hx/graticules/4-3-pb-on-16-9",
            "/api/hx/graticules/anamorphic", "/api/hx/graticules/safe-title",
            "/api/hx/graticules/centre-cross", "/api/hx/graticules/safe-action-color",
            "/api/hx/graticules/safe-title-color", "/api/hx/graticules/centre-cross-color",
            "/api/hx/graticules/outside-safe-action-color", "/api/hx/graticules/sa-vert-start",
            "/api/hx/graticules/sa-horz-start", "/api/hx/graticules/sa-horz-end",
            "/api/hx/graticules/sa-vert-end", "/api/hx/graticules/st-horz-start",
            "/api/hx/graticules/st-horz-end", "/api/hx/graticules/st-vert-start",
            "/api/hx/graticules/st-vert-end", "/api/hx/umd-enabled", "/api/hx/umd-text",
            "/api/hx/umd-foreground", "/api/hx/umd-background", "/api/hx/input-format-overlay",
            "/api/hx/input-format-foreground", "/api/hx/input-format-background",
            "/api/hx/horizontal-flip", "/api/hx/vertical-flip", "/api/hx/horizontal-filter",
            "/api/hx/motion-detect-level",
        }
        seen = set()
        for step in steps:
            if not isinstance(step, dict) or set(step) != {"control", "payload"}:
                raise ValueError("each profile step must have only control and payload")
            path, payload = step["control"], step["payload"]
            if (not isinstance(path, str) or path not in allowed_paths
                    or (model == "MD-LX") != (path == "/api/lx/output-mode")):
                raise ValueError(f"control {path!r} is not available for profile model {model}")
            if not isinstance(payload, dict) or "serial" in payload:
                raise ValueError("profile step payload must be an object without serial")
            identity = (path,)
            if path == "/api/hx/audio-meters":
                field = payload.get("field")
                if not isinstance(field, str):
                    raise ValueError("audio meter field must be a string")
                identity = (path, field)
            elif path in ("/api/hx/audio-pair", "/api/hx/test-audio"):
                output = payload.get("output")
                if not isinstance(output, str):
                    raise ValueError("audio output must be a string")
                identity = (path, output)
                if path == "/api/hx/audio-pair":
                    pair = payload.get("pair")
                    if type(pair) is not int:
                        raise ValueError("audio pair must be an integer")
                    identity = (path, output, pair)
            if identity in seen:
                raise ValueError(f"duplicate control in profile: {path}")
            seen.add(identity)

        applied = []
        # Keep other requests from changing hardware between profile steps.
        with self.usb_lock:
            for index, step in enumerate(steps):
                try:
                    value = control_value(step["control"], step["payload"])
                    self.apply_control(step["control"], serial, value)
                    applied.append({"control": step["control"], "ok": True})
                except Exception as exc:
                    return {"ok": False, "model": model, "serial": serial, "applied": applied,
                            "failed_step": index, "error": f"{type(exc).__name__}: {exc}"}, 409
        return {"ok": True, "model": model, "serial": serial, "applied": applied}, 200


def control_value(path, payload):
    """Translate an existing control endpoint payload into its setter value."""
    if path == "/api/lx/output-mode": return payload.get("mode")
    if path == "/api/hx/audio-meters": return {"field": payload.get("field"), "value": payload.get("value")}
    if path in {"/api/hx/graticules/sa-vert-start", "/api/hx/graticules/sa-horz-start",
                "/api/hx/graticules/sa-horz-end", "/api/hx/graticules/sa-vert-end",
                "/api/hx/graticules/st-horz-start", "/api/hx/graticules/st-horz-end",
                "/api/hx/graticules/st-vert-start", "/api/hx/graticules/st-vert-end"}:
        return payload.get("value")
    if path == "/api/hx/test-audio": return [payload.get("output"), payload.get("code")]
    if path == "/api/hx/audio-pair": return {key: payload.get(key) for key in ("output", "pair", "code")}
    if path == "/api/hx/umd-text": return payload.get("text")
    if path in {"/api/hx/scaler-output-format", "/api/hx/hdmi-output-type", "/api/hx/tpg-pattern",
                "/api/hx/lcd-off-time", "/api/hx/return-to-status-time", "/api/hx/aspect-sd-in",
                "/api/hx/aspect-sd-out", "/api/hx/aspect-image-in", "/api/hx/aspect-image-out",
                "/api/hx/graticules/safe-action-color", "/api/hx/graticules/safe-title-color",
                "/api/hx/graticules/centre-cross-color", "/api/hx/graticules/outside-safe-action-color",
                "/api/hx/umd-foreground", "/api/hx/umd-background", "/api/hx/input-format-overlay",
                "/api/hx/input-format-foreground", "/api/hx/input-format-background",
                "/api/hx/no-signal-foreground", "/api/hx/no-signal-background", "/api/hx/horizontal-filter"}:
        return payload.get("code")
    if path in {"/api/hx/auto-save", "/api/hx/umd-enabled", "/api/hx/1080i-as-psf",
                "/api/hx/output-1-loop", "/api/hx/tpg-enabled", "/api/hx/horizontal-flip",
                "/api/hx/vertical-flip", "/api/hx/graticules/safe-action",
                "/api/hx/safe-action", "/api/hx/graticules/safe-title",
                "/api/hx/graticules/centre-cross"}:
        return payload.get("enabled")
    if path in {"/api/hx/output-3g-b", "/api/hx/motion-detect-level"}: return payload.get("level")
    if path == "/api/hx/overlay-target": return payload.get("target")
    if path == "/api/hx/scaler-reference": return payload.get("reference")
    if path in {"/api/hx/sdi-output-source", "/api/hx/hdmi-output-source", "/api/hx/scaler-source"}:
        return payload.get("source")
    if path in {"/api/hx/graticules/16-9-lb-on-4-3", "/api/hx/graticules/4-3-pb-on-16-9",
                "/api/hx/graticules/anamorphic"}:
        return None
    raise ValueError(f"unknown control: {path}")


def is_loopback_host(host):
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_api_binding(host, api_token):
    if api_token and any(not 0x20 <= ord(char) <= 0x7e for char in api_token):
        raise ValueError("API access passphrase must use printable ASCII characters")
    if not is_loopback_host(host) and not api_token:
        raise ValueError("an API access passphrase is required when binding beyond loopback")


def api_token_from_environment(environ=None):
    environ = os.environ if environ is None else environ
    token = environ.get("DECIMATOR_NET_API_TOKEN")
    if token:
        return token
    encoded = environ.get("DECIMATOR_NET_API_TOKEN_B64")
    if not encoded:
        return None
    try:
        return base64.b64decode(encoded, validate=True).decode("ascii")
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("DECIMATOR_NET_API_TOKEN_B64 must contain a base64-encoded ASCII passphrase") from exc


def handler_for(store, api_token=None):
    class Handler(BaseHTTPRequestHandler):
        def authorize_api(self, path):
            if store.ucp_session or (store.hardware_beta_serial and not api_token):
                # Prevent an arbitrary DNS-rebound host from reaching local fixture data.
                try:
                    host = urlsplit("//" + self.headers.get("Host", "")).hostname or ""
                except ValueError:
                    host = ""
                if not is_loopback_host(host):
                    self.respond(b'{"error":"local test host must be loopback"}', "application/json", 403)
                    return False
            if not path.startswith("/api/") or not api_token:
                return True
            supplied = self.headers.get("Authorization", "")
            expected = f"Bearer {api_token}"
            if hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
                return True
            self.respond(json.dumps({"error": "valid network access passphrase required"}).encode(),
                         "application/json; charset=utf-8", 401)
            return False

        def write_origin_allowed(self):
            if api_token:
                return True
            origin = self.headers.get("Origin")
            host = self.headers.get("Host", "")
            return not origin or origin == f"http://{host}"

        def do_POST(self):
            path = urlsplit(self.path).path
            if not self.authorize_api(path):
                return
            if path == "/api/ucp/fixture/control":
                # Same-origin browser or non-browser local clients only, even with a token.
                origin = self.headers.get("Origin")
                if (origin and origin != "http://" + self.headers.get("Host", "")
                        or self.headers.get_content_type() != "application/json"):
                    self.respond(b'{"error":"same-origin JSON requests only"}', "application/json", 403)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= 4096:
                        raise ValueError("invalid request length")
                    data = json.loads(self.rfile.read(length))
                    result = store.change_ucp_fixture(data["serial"], data["field"], data["value"])
                except (ValueError, KeyError, TypeError, RuntimeError) as exc:
                    self.respond(json.dumps({"error": str(exc)}).encode(), "application/json", 400)
                    return
                self.respond(json.dumps(result).encode(), "application/json")
                return
            if path == "/api/ucp/live/control":
                from .live_control import LiveControlError
                origin = self.headers.get("Origin")
                if (origin and origin != "http://" + self.headers.get("Host", "")
                        or self.headers.get_content_type() != "application/json"):
                    self.respond(b'{"error":"same-origin JSON requests only"}', "application/json", 403)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= 4096:
                        raise ValueError("invalid request length")
                    data = json.loads(self.rfile.read(length))
                    if not isinstance(data, dict) or set(data) != {"serial", "field", "baseline", "value", "register_version"}:
                        raise ValueError("expected serial, field, baseline, value and register_version")
                    result = store.change_ucp_live(**data)
                except LiveControlError as exc:
                    self.respond(json.dumps({"error": str(exc), "report": exc.report}).encode(), "application/json", 409)
                    return
                except (ValueError, KeyError, TypeError, RuntimeError) as exc:
                    self.respond(json.dumps({"error": str(exc)}).encode(), "application/json", 400)
                    return
                self.respond(json.dumps(result).encode(), "application/json")
                return
            if path == "/api/profile/apply":
                if (self.headers.get("Content-Type", "").split(";", 1)[0].strip() != "application/json"
                        or not self.write_origin_allowed()):
                    self.send_error(403)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= 32768:
                        raise ValueError("profile request must be between 1 and 32768 bytes")
                    payload = json.loads(self.rfile.read(length))
                    if not isinstance(payload, dict) or not isinstance(payload.get("serial"), str):
                        raise ValueError("serial is required")
                    result, status = store.apply_profile(payload["serial"], payload.get("profile"))
                except ValueError as exc:
                    self.respond(json.dumps({"error": str(exc)}).encode(), "application/json; charset=utf-8", 400)
                    return
                except Exception as exc:
                    self.respond(json.dumps({"error": f"{type(exc).__name__}: {exc}"}).encode(),
                                 "application/json; charset=utf-8", 500)
                    return
                self.respond(json.dumps(result).encode(), "application/json; charset=utf-8", status)
                return
            if path not in {"/api/lx/output-mode", "/api/hx/hdmi-output-source", "/api/hx/hdmi-output-type", "/api/hx/sdi-output-source", "/api/hx/output-3g-b", "/api/hx/output-1-loop", "/api/hx/1080i-as-psf", "/api/hx/scaler-output-format", "/api/hx/scaler-source", "/api/hx/scaler-reference", "/api/hx/tpg-enabled", "/api/hx/tpg-pattern", "/api/hx/overlay-target", "/api/hx/audio-meters", "/api/hx/test-audio", "/api/hx/audio-pair", "/api/hx/no-signal-foreground", "/api/hx/no-signal-background", "/api/hx/auto-save", "/api/hx/lcd-off-time", "/api/hx/return-to-status-time", "/api/hx/aspect-sd-in", "/api/hx/aspect-sd-out", "/api/hx/aspect-image-in", "/api/hx/aspect-image-out", "/api/hx/graticules/safe-action", "/api/hx/graticules/16-9-lb-on-4-3", "/api/hx/graticules/4-3-pb-on-16-9", "/api/hx/graticules/anamorphic", "/api/hx/graticules/safe-title", "/api/hx/graticules/centre-cross", "/api/hx/graticules/safe-action-color", "/api/hx/graticules/safe-title-color", "/api/hx/graticules/centre-cross-color", "/api/hx/graticules/outside-safe-action-color", "/api/hx/graticules/sa-vert-start", "/api/hx/graticules/sa-horz-start", "/api/hx/graticules/sa-horz-end", "/api/hx/graticules/sa-vert-end", "/api/hx/graticules/st-horz-start", "/api/hx/graticules/st-horz-end", "/api/hx/graticules/st-vert-start", "/api/hx/graticules/st-vert-end", "/api/hx/umd-enabled", "/api/hx/umd-text", "/api/hx/umd-foreground", "/api/hx/umd-background", "/api/hx/input-format-overlay", "/api/hx/input-format-foreground", "/api/hx/input-format-background", "/api/hx/horizontal-flip", "/api/hx/vertical-flip", "/api/hx/horizontal-filter", "/api/hx/motion-detect-level"}:
                self.send_error(404)
                return
            if (self.headers.get("Content-Type", "").split(";", 1)[0].strip() != "application/json"
                    or not self.write_origin_allowed()):
                self.send_error(403)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 1024:
                    raise ValueError("invalid request length")
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict) or not isinstance(payload.get("serial"), str):
                    raise ValueError("serial is required")
                value = (payload.get("mode") if path == "/api/lx/output-mode" else {"field": payload.get("field"), "value": payload.get("value")} if path == "/api/hx/audio-meters" else payload.get("value") if path in {"/api/hx/graticules/sa-vert-start", "/api/hx/graticules/sa-horz-start", "/api/hx/graticules/sa-horz-end", "/api/hx/graticules/sa-vert-end", "/api/hx/graticules/st-horz-start", "/api/hx/graticules/st-horz-end", "/api/hx/graticules/st-vert-start", "/api/hx/graticules/st-vert-end"} else [payload.get("output"), payload.get("code")] if path == "/api/hx/test-audio" else {"output": payload.get("output"), "pair": payload.get("pair"), "code": payload.get("code")} if path == "/api/hx/audio-pair" else payload.get("text") if path == "/api/hx/umd-text" else payload.get("code") if path in {"/api/hx/scaler-output-format", "/api/hx/hdmi-output-type", "/api/hx/tpg-pattern", "/api/hx/lcd-off-time", "/api/hx/return-to-status-time", "/api/hx/aspect-sd-in", "/api/hx/aspect-sd-out", "/api/hx/aspect-image-in", "/api/hx/aspect-image-out", "/api/hx/graticules/safe-action-color", "/api/hx/graticules/safe-title-color", "/api/hx/graticules/centre-cross-color", "/api/hx/graticules/outside-safe-action-color", "/api/hx/umd-foreground", "/api/hx/umd-background", "/api/hx/input-format-overlay", "/api/hx/input-format-foreground", "/api/hx/input-format-background", "/api/hx/no-signal-foreground", "/api/hx/no-signal-background", "/api/hx/horizontal-filter"} else payload.get("enabled") if path in {"/api/hx/auto-save", "/api/hx/umd-enabled", "/api/hx/1080i-as-psf", "/api/hx/output-1-loop", "/api/hx/tpg-enabled", "/api/hx/horizontal-flip", "/api/hx/vertical-flip", "/api/hx/graticules/safe-action", "/api/hx/graticules/safe-title", "/api/hx/graticules/centre-cross"} else payload.get("level") if path in {"/api/hx/output-3g-b", "/api/hx/motion-detect-level"} else payload.get("target") if path == "/api/hx/overlay-target" else payload.get("reference") if path == "/api/hx/scaler-reference" else payload.get("source"))
                result = store.apply_control(path, payload["serial"], value)
            except ValueError as exc:
                self.respond(json.dumps({"error": str(exc)}).encode(), "application/json; charset=utf-8", 400)
                return
            except Exception as exc:
                self.respond(json.dumps({"error": f"{type(exc).__name__}: {exc}"}).encode(), "application/json; charset=utf-8", 500)
                return
            self.respond(json.dumps(result).encode(), "application/json; charset=utf-8")

        def do_GET(self):
            parsed = urlsplit(self.path)
            path = parsed.path
            if not self.authorize_api(path):
                return
            if path == "/api/status":
                self.respond(json.dumps(store.get(), separators=(",", ":")).encode(),
                             "application/json; charset=utf-8")
                return
            if path == "/api/profile/export":
                serial = parse_qs(parsed.query).get("serial", [""])[0]
                try:
                    profile = store.export_profile(serial)
                except ValueError as exc:
                    self.respond(json.dumps({"error": str(exc)}).encode(), "application/json; charset=utf-8", 400)
                    return
                self.respond(json.dumps(profile, ensure_ascii=True, indent=2).encode(),
                             "application/json; charset=utf-8")
                return
            if path == "/":
                path = "/index.html"
            if path not in {"/index.html", "/style.css", "/app.js", "/squashed-spider.svg",
                            "/md-hx-observed-defaults.json", "/md-lx-observed-defaults.json", "/ucp-web.js", "/connection-status.js"}:
                self.send_error(404)
                return
            target = STATIC / path.lstrip("/")
            if not target.is_file():
                self.send_error(404)
                return
            self.respond(target.read_bytes(), MIME[target.suffix])

        def do_OPTIONS(self):
            path = urlsplit(self.path).path
            if not api_token or not path.startswith("/api/"):
                self.send_error(404)
                return
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def respond(self, body, content_type, status=200):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if api_token and urlsplit(self.path).path.startswith("/api/"):
                self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

    return Handler


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, help="settings file written by decimator-net-setup-access")
    parser.add_argument("--host", help="bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="HTTP port (default: 8765)")
    parser.add_argument("--interval", type=float, default=2.0, help="USB poll interval in seconds")
    parser.add_argument("--fixture", type=Path, help="JSON snapshot for UI development without USB")
    parser.add_argument("--hardware-beta", metavar="SERIAL", help="explicit mapped reversible write tests for exactly one authorized off-air device")
    from .ucp_fixture import add_fixture_args, load_fixture_session
    add_fixture_args(parser, required=False)
    args = parser.parse_args(argv)
    if args.hardware_beta and (args.fixture or args.image):
        parser.error("--hardware-beta cannot be combined with fixtures")
    if args.hardware_beta and not re.fullmatch(r"[A-Z0-9]{4,32}", args.hardware_beta):
        parser.error("--hardware-beta requires an exact device serial (case sensitive)")
    if args.hardware_beta:
        from .fleet import MODELS
        if args.hardware_beta[:3] not in MODELS:
            parser.error("--hardware-beta requires a known model prefix")
    if args.fixture and args.image:
        parser.error("--fixture and --image are mutually exclusive")
    if not args.image and (args.layout or args.layout_catalog or args.identity_eeprom):
        parser.error("UCP layout and identity fixtures require --image")
    if args.interval <= 0:
        parser.error("--interval must be positive")
    try:
        settings = os.environ
        if args.env_file:
            settings = {}
            for line in args.env_file.read_text(encoding="ascii").splitlines():
                key, separator, value = line.partition("=")
                if separator:
                    settings[key] = value
        args.host = args.host or settings.get("DECIMATOR_NET_HOST", "127.0.0.1")
        api_token = api_token_from_environment(settings)
        validate_api_binding(args.host, api_token)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.image and not is_loopback_host(args.host):
        parser.error("--image fixture mode requires loopback binding")
    session = load_fixture_session(args, parser) if args.image else None
    if not args.fixture and not session:
        apply_decimctl_04_fixes()
    store = SnapshotStore(args.fixture, session, args.hardware_beta)
    for attempt in range(3):
        store.refresh()
        if args.fixture or session or store.get()["devices"] or attempt == 2:
            break
        time.sleep(0.5)
    server = ThreadingHTTPServer((args.host, args.port), handler_for(store, api_token))

    def sample_loop():
        while not stopped.wait(args.interval):
            try:
                store.refresh()
            except Exception as exc:
                with store.lock:
                    store.snapshot = dict(store.snapshot, sampled_at=utc_now(),
                                          discovery_error=f"{type(exc).__name__}: {exc}")

    stopped = threading.Event()
    sampler = threading.Thread(target=sample_loop, name="decimator-usb-poller", daemon=True)
    sampler.start()
    if args.hardware_beta:
        print("HARDWARE BETA: mapped register writes for one explicitly selected serial. Authorized off-air equipment only; close UCP and all other USB owners.", flush=True)
    print(f"Decimator web panel: http://{args.host}:{server.server_port}/", flush=True)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        stopped.set()
        server.server_close()
        sampler.join(timeout=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
