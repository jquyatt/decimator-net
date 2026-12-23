# Install and try decimator-net

Current staged gateway: **0.2.0b78** and matched Companion **0.2.0-beta.2**. Community hardware beta only; see [model support](model-support.md). The canonical gateway ZIP contains the launcher and gateway wheels only. The independently distributed Companion archive is optional; a convenience ZIP includes both for testers. The b78 candidate is staged separately from the published b77 beta.

## 1. Guided install and demo

Extract the standalone gateway ZIP or optional tester convenience ZIP into a new folder, open Terminal there, and run:

```sh
sh start-decimator-net
```

The terminal first asks **1. Connect real devices (default)** or **2. Try demo mode (no USB)**. Enter accepts 1, only after the interactive prompt. Choose 2 to explore without hardware. Then the script verifies SHA-256 checksums, creates an isolated local environment and installs from the included wheelhouse without network access. Follow the printed loopback URL. Stop with Ctrl+C. Use `--demo` or `--live` to skip the menu (required for non-interactive launches). `--demo --check` verifies/install offline without starting a server; `--live --check` additionally checks native libraries without opening USB. Choose live mode only for authorized off-air hardware. Use `--port` if the default port is occupied.

### Manual installation (optional)

The guided launcher is recommended. If you prefer to create the environment manually:

Use a fresh environment on macOS or Linux. Python **3.10+** is required (Python 3.9 does not qualify). The gateway and pinned driver are pure-Python wheels: the matched set is decimator-net 0.2.0b78, decimctl 0.4+decimatornet.3, pylibftdi 0.24.2; native USB libraries are separate. The tested wheelhouse contains these three wheels and checksum manifest; the standalone gateway ZIP includes the launcher and synthetic examples but not the Companion module. Only the optional tester convenience ZIP includes the separate Companion tarball.

From the directory containing the supplied wheelhouse/ and SHA256SUMS:

```sh
shasum -a 256 -c SHA256SUMS       # macOS; on Linux: sha256sum -c SHA256SUMS
python3 --version
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-index --find-links wheelhouse 'decimator-net==0.2.0b78'
python -m pip check
python -c 'from importlib.metadata import version; print(version("decimator-net"), version("decimctl"), version("pylibftdi"))'
```

Expected: `0.2.0b78 0.4+decimatornet.3 0.24.2`. For a wheelhouse-only delivery, use its supplied SHA256SUMS; stop if verification fails. Do not replace a production environment, reinstall over a working gateway or substitute stock decimctl for the pinned wheel.

### Native USB prerequisites (only for physical devices)

The offline fixture demo doesn't load or open USB. For physical devices, install matching-architecture libftdi1 and libusb using your platform's package manager.

| Platform | Guidance / evidence |
| --- | --- |
| macOS Apple Silicon | b76 and b77 wheel install and offline browser verified on ARM64 Python 3.11. Native libraries must match the interpreter architecture. New physical tests were not performed. |
| macOS Intel | Previous benchmark gateway deployment used macOS 12.7.6 + x86_64 Python 3.14 + MacPorts libraries; not a fresh b77 hardware certification. |
| Linux / Raspberry Pi | Previous legacy bench used Raspberry Pi 4 arm64; native libraries and USB access require local setup. b77 hardware not retested. |
| Windows / other platforms | Not validated for this candidate. |

Debian/Raspberry Pi OS users can install `libftdi1-2`, `libusb-1.0-0` and `python3-venv` if their distro provides Python 3.10+. On macOS with MacPorts, the [libftdi1 port](https://ports.macports.org/port/libftdi1/) and [libusb port](https://ports.macports.org/port/libusb/) provide the native libraries:

```sh
sudo port install libftdi1 libusb
port contents libftdi1
port contents libusb
```

Homebrew users can use `brew install libftdi libusb`. Follow the package manager's installation guidance and do not mix ARM and Intel libraries. The Python package pylibftdi alone is not a replacement for the native libraries; see [native-loader troubleshooting](#native-library-not-found) below.

## 2. Try it without USB

Create two synthetic 512-byte images in a new demo directory. These are invented bytes, not output from a device; they are suitable only for exercising fixture controls.

```sh
mkdir decimator-demo
cd decimator-demo
python - <<'PY'
from pathlib import Path
for prefix in ("KPA", "MQD"):
    raw = bytearray(b"GW" + bytes(510))
    raw[0x7c] = 0xa6
    with Path(prefix + "001.bin").open("xb") as f:
        f.write(raw)
PY
decimator-web --host 127.0.0.1 --port 18765 --image KPA001=KPA001.bin --image MQD001=MQD001.bin
```

Open **http://127.0.0.1:18765**. Choose a synthetic device. The banner should say **OFFLINE FIXTURE · NO USB**. Change an enabled dropdown, or edit text and press Enter/leave the field to commit. Read back the result in the panel; restore by entering the original value. Unknown/unmapped fields remain disabled. The service never opens USB or modifies the supplied image files. Stop with Ctrl+C; restarting with the same images starts from their original values.

### Other offline modes and preview fixtures

| Flag | Purpose |
| --- | --- |
| `--image SERIAL=PATH` | Start the editable in-memory UCP fixture mode; may be repeated. Requires an exact 512-byte GW register image. Loopback only. |
| `--fixture PATH` | Legacy read-only JSON snapshot preview for UI development, mutually exclusive with --image. A sample is in a source checkout at tests/fixtures/status.json. |
| `--layout SERIAL=PATH` | Optional VFA layout payload, 128 bytes per window, alongside matching --image. Local geometry only. |
| `--layout-catalog SERIAL=PATH` | Optional JSON manifest of local layout records; provides mode/window-count/slot selection when matching records exist. Alternative to --layout for that serial. |
| `--identity-eeprom SERIAL=PATH` | Optional private 128-byte local snapshot for read-only custom name. Never share capture data publicly. |

Without a supplied layout fixture, multiview layout editing and previews are unavailable. To generate a safe two-slot synthetic DMON example in your demo directory (stop the previous server first):

```sh
python - <<'PY'
import json
from pathlib import Path
from decimator_net.layout import encode_geometry
for slot in (8, 9):
    windows = [
        dict(x=(i % 2) * 960 + (slot - 8)*5,
             y=(i // 2)*540, width=950, height=530)
        for i in range(4)
    ]
    payload = encode_geometry(bytes(4*128), windows)
    with Path(f"layout-{slot}.bin").open("xb") as f:
        f.write(payload)
catalog = {
    "selected": [3, 4, 8],
    "layouts": [{"key": [3, 4, i], "payload": f"layout-{i}.bin"} for i in (8, 9)],
}
with Path("layouts.json").open("x") as f:
    json.dump(catalog, f)
PY
decimator-web --host 127.0.0.1 --port 18765 --image MQD001=MQD001.bin --layout-catalog MQD001=layouts.json
```

Choose Layouts and enable Show Border or Show Aspect to inspect the illustrative grid. Slot selection stays within the supplied catalog; no device bank is accessed. Other fields may stay disabled because the synthetic baseline has no compatible mapping.

The separate JSON-only fixture entry point remains available for Companion or developers needing only the fixture API:

```sh
python -m decimator_net.ucp_fixture --image KPA001=KPA001.bin --image MQD001=MQD001.bin --port 18766
```

That server binds loopback and does not serve the web panel; use the preceding `decimator-web` if you want browser controls.

Read-only CLI tools (on a local image, not a physical device):

```sh
decimator-net --fixture-inspect KPA001 KPA001.bin
decimator-net --control-testable KPA001 --fleet-fixture KPA001.bin
```

## 3. Connect Companion

Use a separate test Companion configuration or back up your existing configuration first. Obtain the separate `companion-decimator-net-0.2.0-beta.2.tgz` artifact from the canonical [companion-module-decimator-net repository](https://github.com/jquyatt/companion-module-decimator-net), once released, or use the locally staged file. Keep the independently downloaded tarball outside the extracted standalone gateway directory. The optional convenience tester ZIP also includes this exact tarball. The b78 and Companion beta.2 candidates are not yet published.

1. Obtain that specific Companion tarball separately. In Companion, use **Modules → Import module package** (see the [Bitfocus module guide](https://companion.free/user-guide/v5.1/config/modules/)).
2. Create a decimator-net connection pinned to 0.2.0-beta.2. For the browser demo use `http://127.0.0.1:18765`; for the JSON-only fixture use `http://127.0.0.1:18766`.
3. Set its serial to the simulated `KPA001` or `MQD001`, with Companion on the same computer as the loopback service. Set the access passphrase only if the chosen service requires one.
4. Enable only after setting the correct fixture URL and serial. Verify connection status and read-only variables before trying an enabled fixture action. Restore the original fixture value after each test.

The matched module and gateway both default to `candidate_version: "0.2.0b78"`. For an older package or different tested gateway, correct the version and hash to the exact gateway tested before validation. Avoid claiming module version parity with the gateway version. If Companion will not import the beta package, report the platform/version and error; do not disable application security globally.

## 4. Physical devices — read-only first

Only operate equipment you own or are authorized to test, off-air and isolated. Stop any service already controlling that hardware; close UCP and competing USB/VirtualHere clients first. Do not run multiple USB owners.

After native library detection works, scan once from the same virtual environment:

```sh
decimator-net --fleet
```

The scan is a read-only operation, but it **does open supported USB devices**. Output may contain raw values, full serial numbers and custom names; inspect locally. Recognized identity-only means the pinned driver has no compatible mapping. A failed read is not proof of missing USB hardware. See [model support](model-support.md).

For a separate authorized operator test using the local browser gateway:

```sh
decimator-web --host 127.0.0.1 --port 8765
```

Generic new-model controls remain read-only in standard mode. To test candidate mapped controls on one authorized off-air serial, stop the existing gateway and stock UCP, then run `sh start-decimator-net --hardware-beta SERIAL` (or choose option 3). Direct manual service launch: `decimator-web --hardware-beta SERIAL`. Known Auto Save must be Off; the beta never changes Auto Save. Set that in stock UCP before closing it. Green labels identify fields available for this serial and current register version; a confirmation accompanies each web edit. Record baseline, test one field, independently observe physical behavior, restore it using its current value as comparison baseline, and review the last readback report. A mismatch leads to at most one guarded rollback attempt; stop on failure. No automatic retries by frontend or Companion. The same API is available to Companion only when its own hardware-beta opt-in is enabled. Do not run a second gateway or UCP concurrently. Unknown, unsafe and unsupported controls remain disabled. Existing legacy HX V2/LX routes remain separate in standard mode. Do not rely on this beta for live shows or test factory reset, firmware, EEPROM, flash or whole-bank writes. Follow the [stock UCP hardware sweep](ucp-hardware-sweep.md) if independent reversible hardware proof is authorized.

The default HTTP endpoint is local. Firewalls, private VPNs and TLS are separate setup choices for authorized remote access. Binding beyond loopback requires a nonempty API passphrase (set using `decimator-net-setup-access --env-file /path/to/new/service.env`, then pass that file with `decimator-web --env-file /path/to/new/service.env`). A passphrase does not encrypt plain HTTP. Do not expose it publicly; keep secrets out of logs, commands shared online and screenshots.

## Troubleshooting

### Native library not found

If the gateway reports `LibraryMissingError: libftdi library not found`, first check that the libraries are installed and match the **interpreter** architecture, not just the CPU. On macOS:

```sh
python -c 'import platform; print("Python architecture:", platform.machine())'
python -c 'import ctypes.util; print("libftdi:", ctypes.util.find_library("ftdi1")); print("libusb:", ctypes.util.find_library("usb-1.0"))'
```

MacPorts normally installs its dylibs under `/opt/local/lib`. Check the exact installed paths and architectures:

```sh
ls -l /opt/local/lib/libftdi1.dylib /opt/local/lib/libusb-1.0.dylib
file -L /opt/local/lib/libftdi1.dylib /opt/local/lib/libusb-1.0.dylib
```

If both files are present but discovery prints `None`, test the library search path with the same Python that launches the service (no USB opened):

```sh
DYLD_LIBRARY_PATH=/opt/local/lib python -c 'import ctypes,ctypes.util; paths=[ctypes.util.find_library(n) for n in ("ftdi1","usb-1.0")]; print(paths); assert all(paths); [ctypes.CDLL(p) for p in paths]'
```

If this finds and loads both libraries, use the same command-scoped `DYLD_LIBRARY_PATH=/opt/local/lib` for the authorized fleet scan or web service. An Intel MacPorts bench exposed this distinction between files installed and runtime discovery. For Homebrew, replace the path with `$(brew --prefix)/lib`. If library architecture or dependency loading still fails, resolve that before USB testing. Do not disable system integrity protections or use blanket sudo for the gateway.

### Read the browser connection indicator

The indicator above the tabs distinguishes gateway transport errors or a missing passphrase, explicit native USB-library errors, no supported devices detected, permission/busy errors when reported, read failures, identity-only devices and simulated fixture mode. A generic read failure or ambiguous FTDI error is not automatically diagnosed as a permission or busy issue. A green fixture indicator does not establish physical USB access. If the gateway stops responding, controls are disabled until status returns.

### No devices, intermittent discovery, or ports already in use

- Stop competing USB owners (including stock UCP or the service on the previous host when using USB forwarding). Check the physical cable and host OS USB visibility.
- If the HTTP service opens but lists no devices, check its discovery status and the library loader diagnostics first. A responsive HTTP page alone does not prove USB access.
- If a prefix has no driver mapping, submit a redacted identity-only report instead of forcing another model's register map. If register access fails, preserve the actual error and do not attempt writes.
- If Python is too old, install a compatible interpreter and recreate the test virtual environment. Do not modify system Python. If the port is occupied, use another local port, and update Companion's URL accordingly. Do not kill an unknown process.
- If Companion connects but sees the wrong model, check the configured URL, serial and candidate version. Fixture URLs must stay on the fixture host's loopback address.

## 5. Report and roll back

Use the [feedback guide and local JSON validator](ucp-beta-feedback.md). Stop the test server with Ctrl+C and remove only the isolated test configuration/connection or environment you created; leave the original installation alone. If a physical test was separately authorized, restore the exact baseline in stock UCP before disconnecting.

No report is sent automatically. Review and redact it before using any agreed community reporting channel.
