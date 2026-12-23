"""Safety and installer unit checks; no devices or external services."""
import argparse
import importlib.util
import io
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("launcher", Path(__file__).with_name("start_decimator_net.py"))
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.files = (*launcher.WHEELS, "start-decimator-net", "start_decimator_net.py")
        for name in self.files:
            p = self.root / name
            p.parent.mkdir(exist_ok=True)
            p.write_bytes(name.encode())
        self.manifest = self.root / "SHA256SUMS"
        self.rehash()

    def rehash(self):
        self.manifest.write_text("".join(f"{launcher.sha256(self.root/name)}  {name}\n"
                                         for name in self.files))

    def test_explicit_flags_skip_menu_even_without_tty(self):
        with patch("builtins.input") as read:
            self.assertEqual(launcher.choose_mode(argparse.Namespace(live=True,demo=False)), "live")
            self.assertEqual(launcher.choose_mode(argparse.Namespace(live=False,demo=True)), "demo")
            read.assert_not_called()

    def test_explicit_hardware_beta_serial_skips_menu(self):
        with patch("builtins.input") as read:
            self.assertEqual(launcher.choose_mode(argparse.Namespace(live=False,demo=False,hardware_beta="MQD001")), "hardware-beta")
            read.assert_not_called()

    def test_menu_requires_exact_serial(self):
        args=argparse.Namespace(live=False,demo=False,hardware_beta=None)
        with patch.object(launcher.sys.stdin,"isatty",return_value=True), patch.object(launcher.sys.stdout,"isatty",return_value=True), patch("builtins.input",side_effect=["3","bad serial","3","MQD001"]):
            self.assertEqual(launcher.choose_mode(args),"hardware-beta")
            self.assertEqual(args.hardware_beta,"MQD001")

    def test_noninteractive_requires_mode(self):
        with patch.object(launcher.sys.stdin,"isatty",return_value=False), patch("builtins.input") as read:
            with self.assertRaisesRegex(launcher.LaunchError,"Non-interactive launch requires"):
                launcher.choose_mode(argparse.Namespace(live=False,demo=False))
            read.assert_not_called()

    def test_interactive_default_live_only_after_prompt(self):
        with patch.object(launcher.sys.stdin,"isatty",return_value=True), patch.object(launcher.sys.stdout,"isatty",return_value=True), patch("builtins.input",return_value="") as read:
            self.assertEqual(launcher.choose_mode(argparse.Namespace(live=False,demo=False)),"live")
            read.assert_called_once()

    def test_interactive_invalid_reprompts_then_demo(self):
        with patch.object(launcher.sys.stdin,"isatty",return_value=True), patch.object(launcher.sys.stdout,"isatty",return_value=True), patch("builtins.input",side_effect=["wrong","2"]) as read:
            self.assertEqual(launcher.choose_mode(argparse.Namespace(live=False,demo=False)),"demo")
            self.assertEqual(read.call_count,2)

    def test_interactive_eof_clean_cancel(self):
        with patch.object(launcher.sys.stdin,"isatty",return_value=True), patch.object(launcher.sys.stdout,"isatty",return_value=True), patch("builtins.input",side_effect=EOFError):
            self.assertIsNone(launcher.choose_mode(argparse.Namespace(live=False,demo=False)))

    def test_interactive_interrupt_cancels_before_setup(self):
        with patch.object(launcher.sys.stdin,"isatty",return_value=True), patch.object(launcher.sys.stdout,"isatty",return_value=True), patch("builtins.input",side_effect=KeyboardInterrupt), patch.object(launcher,"verify_bundle") as verify:
            with self.assertRaises(KeyboardInterrupt):
                launcher.main([])
            verify.assert_not_called()

    def test_conflicting_flags_rejected_before_setup(self):
        with patch.object(launcher,"verify_bundle") as verify:
            with self.assertRaises(SystemExit):
                launcher.main(["--live","--demo"])
            verify.assert_not_called()

    def test_matched_hashes(self):
        self.assertEqual(set(launcher.verify_bundle(self.root)), set(launcher.WHEELS))

    def add_companion(self, name=None, listed=True):
        name = name or launcher.COMPANION_FILE
        path = self.root / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"test archive")
        if listed:
            self.files += (name,)
            self.rehash()
        return path

    def test_optional_matching_archive_is_verified(self):
        self.add_companion()
        self.assertEqual(set(launcher.verify_bundle(self.root)), set(launcher.WHEELS))

    def test_optional_matching_archive_must_be_listed(self):
        self.add_companion(listed=False)
        with self.assertRaisesRegex(launcher.LaunchError, "not listed in SHA256SUMS"):
            launcher.verify_bundle(self.root)

    def test_optional_matching_archive_tampered(self):
        path = self.add_companion()
        path.write_bytes(b"tampered")
        with self.assertRaisesRegex(launcher.LaunchError, "Checksum mismatch"):
            launcher.verify_bundle(self.root)

    def test_wrong_companion_archive_not_silently_ignored(self):
        self.add_companion("companion-decimator-net-0.1.75-beta.1.tgz", listed=False)
        with self.assertRaisesRegex(launcher.LaunchError, "Unexpected Companion archive"):
            launcher.verify_bundle(self.root)

    def test_wrong_companion_archive_even_if_listed(self):
        self.add_companion("companion-decimator-net-0.1.75-beta.1.tgz")
        with self.assertRaisesRegex(launcher.LaunchError, "Unexpected Companion archive"):
            launcher.verify_bundle(self.root)

    def test_matched_and_wrong_archive_rejected_together(self):
        self.add_companion()
        self.add_companion("companion-decimator-net-0.1.75-beta.1.tgz", listed=False)
        with self.assertRaisesRegex(launcher.LaunchError, "Unexpected Companion archive"):
            launcher.verify_bundle(self.root)

    def test_optional_companion_nested_mismatch(self):
        self.add_companion("nested/companion-decimator-net-0.1.75-beta.1.tgz")
        with self.assertRaisesRegex(launcher.LaunchError, "Unexpected Companion archive"):
            launcher.verify_bundle(self.root)

    def test_corrupted_wheel(self):
        (self.root / launcher.WHEELS[0]).write_text("tampered")
        with self.assertRaisesRegex(launcher.LaunchError, "Checksum mismatch"):
            launcher.verify_bundle(self.root)

    def test_missing_required_manifest_entry(self):
        self.manifest.write_text("\n".join(self.manifest.read_text().splitlines()[:-1]))
        with self.assertRaisesRegex(launcher.LaunchError, "Required manifest entries"):
            launcher.verify_bundle(self.root)

    def test_path_traversal(self):
        self.manifest.write_text(self.manifest.read_text() + "a"*64 + "  ../escape\n")
        with self.assertRaisesRegex(launcher.LaunchError, "Invalid or duplicate"):
            launcher.verify_bundle(self.root)

    def test_duplicate_entries(self):
        self.manifest.write_text(self.manifest.read_text() + self.manifest.read_text().splitlines()[0]+"\n")
        with self.assertRaisesRegex(launcher.LaunchError, "Invalid or duplicate"):
            launcher.verify_bundle(self.root)

    def test_symlink_file(self):
        p = self.root / launcher.WHEELS[0]
        other = self.root / "other"
        other.write_bytes(p.read_bytes())
        p.unlink()
        p.symlink_to(other)
        with self.assertRaisesRegex(launcher.LaunchError, "Refusing symbolic link"):
            launcher.verify_bundle(self.root)

    def test_unknown_existing_environment_not_overwritten(self):
        d = self.root / launcher.STATE_NAME
        d.mkdir()
        sent = d / "keep"
        sent.write_text("do not overwrite")
        with self.assertRaisesRegex(launcher.LaunchError, "not a complete installation"):
            launcher.prepare_env(self.root, {}, {})
        self.assertEqual(sent.read_text(), "do not overwrite")

    def test_demo_is_idempotent_and_does_not_overwrite(self):
        state = self.root / launcher.STATE_NAME
        state.mkdir()
        first = launcher.prepare_demo(state)
        second = launcher.prepare_demo(state)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 10)
        path = state / "demo" / "MQD001.bin"
        self.assertEqual(len(path.read_bytes()), 512)
        path.write_text("User's file")
        with self.assertRaisesRegex(launcher.LaunchError, "Existing demo file differs"):
            launcher.prepare_demo(state)
        self.assertEqual(path.read_text(), "User's file")

    def test_busy_port_fails_without_stopping_other_process(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            with self.assertRaisesRegex(launcher.LaunchError, "never stops other processes"):
                launcher.preflight_port(port)
            self.assertEqual(sock.getsockname()[1], port)

    @patch.object(launcher.platform, "system", return_value="Linux")
    @patch.object(launcher.subprocess, "run")
    def test_native_loader_failure_stops_with_guidance(self, mocked, _):
        mocked.return_value = subprocess.CompletedProcess([], 1, "", "LibraryMissingError: libftdi library not found")
        with self.assertRaisesRegex(launcher.LaunchError, "No device was opened"):
            launcher.native_preflight(Path("python"), {})
        args = mocked.call_args.args[0]
        self.assertIn("Driver()", args[-1])
        self.assertNotIn("list_devices", args[-1])
        self.assertNotIn("Device(", args[-1])

    @patch.object(launcher.platform, "system", return_value="Linux")
    @patch.object(launcher.subprocess, "run")
    def test_native_loader_success_without_enumeration(self, mocked, _):
        mocked.return_value = subprocess.CompletedProcess([], 0, "libftdi: libftdi1\nlibusb: libusb-1.0", "")
        self.assertEqual(launcher.native_preflight(Path("python"), {"PATH": "/usr/bin"}), {"PATH": "/usr/bin"})

    def test_isolated_environment_ignores_existing_gateway_and_pip_config(self):
        with patch.dict(launcher.os.environ,
                        {"DECIMATOR_NET_HOST":"0.0.0.0", "DECIMATOR_NET_API_TOKEN":"secret",
                         "PIP_INDEX_URL":"bad", "PYTHONPATH":"bad", "VIRTUAL_ENV":"bad", "KEEP":"value"},
                        clear=True):
            self.assertEqual(launcher.clean_env(), {"KEEP": "value"})


if __name__ == "__main__":
    unittest.main()
