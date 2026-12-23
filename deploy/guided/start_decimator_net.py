#!/usr/bin/env python3
"""Offline, bundle-local b78 installer and foreground launcher."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import socket
import subprocess
import sys

GATEWAY = "0.2.0b78"
DRIVER = "0.4+decimatornet.3"
PYLIBFTDI = "0.24.2"
COMPANION = "0.2.0-beta.2"
WHEELS = (
    f"wheelhouse/decimator_net-{GATEWAY}-py3-none-any.whl",
    f"wheelhouse/decimctl-{DRIVER}-py3-none-any.whl",
    f"wheelhouse/pylibftdi-{PYLIBFTDI}-py3-none-any.whl",
)
COMPANION_FILE = f"companion-decimator-net-{COMPANION}.tgz"
STATE_NAME = ".decimator-net-b78"
MARKER = "installed.json"
DEMO_PREFIXES = ("CLD", "LXA", "KPA", "MQD", "MQC")
HOST = "127.0.0.1"


class LaunchError(Exception):
    pass


def fail(message):
    raise LaunchError(message)


def check_plain(path):
    if path.is_symlink():
        fail(f"Refusing symbolic link: {path.name}")


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_bundle(root):
    manifest = root / "SHA256SUMS"
    check_plain(manifest)
    if not manifest.is_file():
        fail("SHA256SUMS is missing. Re-extract the complete gateway beta ZIP.")
    expected = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"([0-9a-fA-F]{64})[ \t]+\*?([^\r\n]+)", line)
        if not match:
            fail("SHA256SUMS contains an invalid line.")
        hexdigest, relative = match.groups()
        path = PurePosixPath(relative)
        if path.is_absolute() or ".." in path.parts or str(path) != relative or relative in expected:
            fail(f"Invalid or duplicate manifest path: {relative}")
        cursor = root
        for part in path.parts:
            cursor = cursor / part
            check_plain(cursor)
        if not cursor.is_file():
            fail(f"Missing bundle file: {relative}")
        if sha256(cursor) != hexdigest.lower():
            fail(f"Checksum mismatch: {relative}. Re-extract from the original ZIP; do not continue.")
        expected[relative] = hexdigest.lower()
    exact = set(WHEELS) | {"start-decimator-net", "start_decimator_net.py"}
    missing = exact - expected.keys()
    if missing:
        fail("Required manifest entries missing: " + ", ".join(sorted(missing)))
    # The gateway is released independently. A convenience bundle may include
    # one optional, matching Companion package beside the launcher. Inspect both
    # manifest names (including nested paths) and actual sibling filenames so a
    # mismatched or unlisted tarball is not silently ignored.
    def companion_archive(name):
        normalized = PurePosixPath(name).name.lower()
        return "companion" in normalized and normalized.endswith((".tgz", ".tar.gz"))
    archives = {name for name in expected if companion_archive(name)}
    archives.update(item.name for item in root.iterdir() if companion_archive(item.name))
    if archives - {COMPANION_FILE}:
        fail("Unexpected Companion archive: " + ", ".join(sorted(archives - {COMPANION_FILE})) +
             f". The optional convenience package must be {COMPANION_FILE}; remove the unexpected "
             "archive or re-extract a clean gateway release.")
    if archives and COMPANION_FILE not in expected:
        fail(f"Optional Companion archive {COMPANION_FILE} is not listed in SHA256SUMS. "
             "Obtain a verified standalone module or re-extract the convenience ZIP.")
    companion_status = ("Optional Companion convenience archive also verified." if archives else
                        "Companion is a separate optional release; no module archive included.")
    print(f"Verified {len(expected)} checksums, including all three pinned gateway wheels. "
          + companion_status, flush=True)
    return {p: expected[p] for p in WHEELS}


def clean_env():
    # Ignore inherited project/Python/pip configuration. This is a foreground,
    # loopback-only test environment, not the user's existing production service.
    return {k: v for k, v in os.environ.items()
            if not (k.startswith(("PIP_", "PYTHON", "DECIMATOR_NET_")) or k == "VIRTUAL_ENV")}


def child_run(args, env=None):
    return subprocess.run([str(x) for x in args], env=env, check=True)


def read_versions(python, env):
    code = (
        "from importlib.metadata import version; import json;"
        " print(json.dumps([version('decimator-net'),version('decimctl'),version('pylibftdi')]))"
    )
    result = subprocess.run([str(python), "-I", "-c", code], env=env, check=True,
                            capture_output=True, text=True)
    if json.loads(result.stdout) != [GATEWAY, DRIVER, PYLIBFTDI]:
        fail("The existing beta environment has unexpected installed versions. "
             f"Rename {STATE_NAME} and rerun to build a clean environment.")
    child_run([python, "-I", "-m", "pip", "--isolated", "check"], env)


def prepare_env(root, wheel_hashes, env):
    state = root / STATE_NAME
    check_plain(state)
    venv = state / "venv"
    marker = state / MARKER
    python = venv / "bin" / "python"
    if state.exists():
        check_plain(venv)
        check_plain(marker)
        if not state.is_dir() or not marker.is_file() or not python.is_file():
            fail(f"Existing {STATE_NAME} is not a complete installation. Rename it and rerun; "
                 "nothing has been overwritten.")
        if json.loads(marker.read_text()) != wheel_hashes:
            fail(f"Existing {STATE_NAME} is for different wheel hashes. Rename it and rerun.")
        print("Reusing the bundle-local Python environment.", flush=True)
    else:
        # Exclusive creation prevents clobbering another run or any unknown path.
        state.mkdir(mode=0o700)
        print("Creating a private environment. Installing the three verified local wheels…", flush=True)
        try:
            child_run([sys.executable, "-I", "-m", "venv", venv], env)
            child_run([python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check",
                       "install", "--no-index", "--no-deps", "--no-cache-dir",
                       *(root / name for name in WHEELS)], env)
            # Do not mark an incomplete or inconsistent environment as reusable.
            read_versions(python, env)
            with marker.open("x", encoding="utf-8") as handle:
                json.dump(wheel_hashes, handle, indent=2, sort_keys=True)
                handle.write("\n")
        except (OSError, subprocess.CalledProcessError, LaunchError) as exc:
            fail(f"Offline installation did not complete: {exc}\n"
                 f"Rename the incomplete {STATE_NAME} directory before retrying. "
                 "If venv/ensurepip is missing, install the matching python3-venv package "
                 "or use a Python installer that includes pip.")
        return state, python
    read_versions(python, env)
    return state, python


def write_once(path, content):
    check_plain(path)
    try:
        with path.open("xb") as handle:
            handle.write(content)
    except FileExistsError:
        if not path.is_file() or path.read_bytes() != content:
            fail(f"Existing demo file differs: {path.name}. Rename it before retrying; "
                 "the launcher will not replace it.")
    return path


def prepare_demo(state):
    demo = state / "demo"
    check_plain(demo)
    demo.mkdir(exist_ok=True)
    raw = bytearray(b"GW" + bytes(510))
    raw[0x7C] = 0xA6
    args = []
    for prefix in DEMO_PREFIXES:
        serial = prefix + "001"
        image = write_once(demo / f"{serial}.bin", bytes(raw))
        args.extend(("--image", f"{serial}={image}"))
    # Layout files are optional. The simple demo deliberately avoids extra
    # fixture formats; the guided advanced layout example is in the quick start.
    return args


# These properties load libraries and configure ctypes signatures only; they
# never enumerate devices, instantiate a Device, or open FTDI/USB.
PROBE = """from pylibftdi.driver import Driver
d=Driver()
print('libftdi:', d.fdll._name)
print('libusb:', d._libusb._name)
"""


def native_preflight(python, env):
    trial_envs = [env]
    if platform.system() == "Darwin":
        # Keep manager-specific prefixes separate; try the environment as provided
        # first. Never alter the user's shell, global loader settings or files.
        for directory in ("/opt/homebrew/lib", "/opt/local/lib", "/usr/local/lib"):
            if (Path(directory) / "libftdi1.dylib").is_file() and (Path(directory) / "libusb-1.0.dylib").is_file():
                patched = dict(env)
                old = patched.get("DYLD_LIBRARY_PATH")
                patched["DYLD_LIBRARY_PATH"] = directory + (os.pathsep + old if old else "")
                trial_envs.append(patched)
    errors = []
    for trial in trial_envs:
        result = subprocess.run([str(python), "-I", "-c", PROBE], env=trial,
                                capture_output=True, text=True)
        if result.returncode == 0:
            print("Native loader preflight passed (no USB device was opened).", flush=True)
            print(result.stdout.strip(), flush=True)
            return trial
        err = result.stderr.strip().splitlines()
        errors.append(err[-1] if err else f"probe exited {result.returncode}")
    hint = ("macOS: install libftdi and libusb with Homebrew (brew install libftdi libusb), "
            "or MacPorts (sudo port install libftdi1 libusb) using the same architecture as Python. "
            "For custom prefixes, set DYLD_LIBRARY_PATH to the matching lib directory. "
            "An existing installation can be undiscoverable or the wrong architecture. "
            if platform.system() == "Darwin" else
            "Linux: install libftdi1-2 and libusb-1.0-0 (Debian/Raspberry Pi OS), "
            "or your distro's equivalent native packages; ensure their architecture matches Python. "
            "If USB access later fails, check cable, USB permissions and exclusive device ownership. ")
    fail("Native USB libraries could not be loaded. No device was opened.\n"
         + "\n".join(dict.fromkeys(errors)) + "\n" + hint
         + "No packages were installed automatically by this preflight. "
         "Use sh start-decimator-net --demo without native libraries.")


def preflight_port(port):
    # Probe availability locally, before the live gateway can enumerate a device.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        # Match ThreadingHTTPServer so a closed session in TIME_WAIT can restart.
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((HOST, port))
            s.listen(1)
        except OSError as exc:
            fail(f"Cannot bind {HOST}:{port}: {exc}. Another service may be running. "
                 "Choose an unused --port; the launcher never stops other processes.")


def choose_mode(args):
    """Select one explicit mode before any setup or USB work."""
    if getattr(args, "hardware_beta", None):
        return "hardware-beta"
    if args.live:
        return "live"
    if args.demo:
        return "demo"
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        fail("Non-interactive launch requires an explicit --live, --demo or --hardware-beta SERIAL flag. "
             "Use --demo --check for offline verification without USB or a server.")
    print("1. Connect real devices (default)")
    print("2. Try demo mode (no USB)")
    print("3. Hardware beta: test mapped writes on one authorized device")
    print("Select real devices only for authorized, off-air equipment.")
    while True:
        try:
            choice = input("Choose [1/2/3] (default 1): ").strip()
        except EOFError:
            print("\nCancelled. No installation or device access was started.", flush=True)
            return None
        if choice in ("", "1"):
            return "live"
        if choice == "2":
            return "demo"
        if choice == "3":
            try:
                serial = input("Enter exact device serial for off-air hardware beta: ").strip()
            except EOFError:
                return None
            if not re.fullmatch(r"[A-Z0-9]{4,32}", serial):
                print("Invalid serial; use the exact serial shown on your device.")
                continue
            args.hardware_beta = serial
            return "hardware-beta"
        print("Please enter 1, 2 or 3.")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=f"decimator-net {GATEWAY} offline installer + single-host launcher (macOS/Linux)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--demo", action="store_true", help="synthetic fixtures only; no USB; skips menu")
    group.add_argument("--live", action="store_true", help="explicitly connect USB hardware on this host; skips menu")
    group.add_argument("--hardware-beta", metavar="SERIAL", help="explicitly enable mapped candidate writes on one authorized off-air serial")
    parser.add_argument("--check", action="store_true", help="verify/install and preflight only; no USB or server")
    parser.add_argument("--port", type=int, default=8765, help="loopback HTTP port (default 8765)")
    args = parser.parse_args(argv)
    if args.hardware_beta and not re.fullmatch(r"[A-Z0-9]{4,32}", args.hardware_beta):
        parser.error("hardware beta needs an exact serial")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be 1 through 65535")
    if sys.version_info < (3, 10):
        fail("Python 3.10 or newer is required.")
    if platform.system() not in {"Darwin", "Linux"}:
        fail("The guided launcher is supported on macOS and Linux only.")
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        fail("Do not use sudo or run as root. The launcher creates only a local environment.")
    mode = choose_mode(args)
    if mode is None:
        return 0
    print(f"decimator-net {GATEWAY} | Python {platform.python_version()} | "
          f"{platform.system()} {platform.machine()}", flush=True)
    root = Path(__file__).resolve().parent
    wheel_hashes = verify_bundle(root)
    env = clean_env()
    state, python = prepare_env(root, wheel_hashes, env)
    if mode in {"live", "hardware-beta"}:
        env = native_preflight(python, env)
        extra = ["--hardware-beta", args.hardware_beta] if mode == "hardware-beta" else []
        print("HARDWARE BETA: physical writes to mapped controls on exactly one serial." if mode == "hardware-beta" else "LIVE mode: standard controls.")
        print("Disconnect competing USB owners (UCP, other gateways, USB forwarding). "
              "Only use authorized off-air hardware.", flush=True)
    else:
        extra = prepare_demo(state)
        print("DEMO mode: five synthetic devices, no USB access.", flush=True)
    if args.check:
        print("Preflight complete. No server or USB device was opened. "
              "Run again without --check to launch.", flush=True)
        return 0
    preflight_port(args.port)
    print(f"Open http://{HOST}:{args.port}/ in your browser.\n"
          "Leave this Terminal open. Press Ctrl+C here to stop. "
          "For rollback, stop and rename/delete only this extracted beta folder.", flush=True)
    os.execve(str(python), [str(python), "-I", "-m", "decimator_net.web",
                            "--host", HOST, "--port", str(args.port), *extra], env)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (LaunchError, OSError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"decimator-net: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nStopped. No existing service was modified.", file=sys.stderr)
        sys.exit(130)
