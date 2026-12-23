# Start the decimator-net gateway beta

For macOS and Linux. Extract the entire ZIP into a **new folder**. In Terminal, go
to that folder and run:

```sh
sh start-decimator-net
```

The launcher needs Python 3.10 or later. It finds Python, verifies the complete
bundle checksum manifest (including the three pinned gateway wheels, plus the
optional Companion archive if distributed together), builds a private virtual environment inside the extracted folder,
and installs from those wheels without downloading anything. The interactive
terminal first offers:

```text
1. Connect real devices (default)
2. Try demo mode (no USB)
```

Press Enter for option 1 only when the equipment is authorized and off-air.
Choose 2 to explore five synthetic devices without discovering or opening USB.
Invalid choices are prompted again; Ctrl+C or EOF cancels before setup. Open
the printed URL in your browser, normally
http://127.0.0.1:8765. Leave Terminal open.

- To verify/install and check the demo prerequisites without starting a server:
  `sh start-decimator-net --demo --check`
- To skip the menu, use `--live`, `--demo` or `--hardware-beta SERIAL`. A mode is required when not running in an interactive terminal. Without a flag, interactive `--check` presents the same menu; neither preflight opens USB or starts a server.
- To choose a different available local port: `sh start-decimator-net --port 18765`
- To choose a Python explicitly: `DECIMATOR_PYTHON=/path/to/python3 sh start-decimator-net`
- To test authorized, off-air hardware deliberately:
  `sh start-decimator-net --live --check` (native loader only, no USB), then
  `sh start-decimator-net --live` once the native loader passes and the device is
  exclusively owned by this gateway.

The live preflight uses the native driver loader without opening or enumerating
USB devices. If libftdi/libusb cannot be loaded, it points to platform-specific
prerequisites and stops. It will **not** install system packages, use sudo, alter
USB permissions, start any background service, or stop another running service.
Only a selected live launch opens USB after preflight; existing documented
legacy controls retain their existing gates.

For native dependencies, macOS use Homebrew `brew install libftdi libusb` or
MacPorts `sudo port install libftdi1 libusb` (one matching-architecture manager,
installed separately by you). The launcher tries known manager library paths
without modifying global shell settings. On Debian/Raspberry Pi OS install the
matching `libftdi1-2`, `libusb-1.0-0`, and if needed `python3-venv` packages.
Other Linux distros need equivalent native packages. The demo does not require
those USB libraries. See the project quick start for detailed troubleshooting.

## Companion

Companion is an independent release; it is not needed to start or use the gateway.
For an optional convenience bundle, the compatible included module archive is
`companion-decimator-net-0.2.0-beta.2.tgz`. For the standalone gateway ZIP, download
that separately staged Companion module package (canonical source: [companion-module-decimator-net](https://github.com/jquyatt/companion-module-decimator-net)). The b78 candidate is staged separately from the published b77 beta. Keep the independent archive outside the extracted standalone gateway folder and verify its release hash before importing. Import the module archive using Companion's
module package importer on a separate isolated/test configuration. Set the
connection's Base URL to **the exact address printed by this launcher** (use
the port you launched, e.g. `http://127.0.0.1:8765`). In demo mode select one of
the synthetic serials shown in the web panel (CLD001, LXA001, KPA001, MQD001,
MQC001). In authorized live mode use only the actual local device serial after
checking the gateway status; do not disclose actual serials publicly.

## Stop, retry, rollback

Press Ctrl+C in the launching Terminal to stop. The launcher keeps everything
it creates under `.decimator-net-b78/` in the extracted folder; it never
overwrites different existing demo files. Re-running reuses the verified
environment. If the first installation failed, or an old beta environment is
detected, follow the message to rename that specific directory and retry.
Stopping and deleting the extracted beta folder removes the local test
installation (remove any isolated Companion test connection separately).
Nothing is installed into a production gateway or global Python.

The checksum manifest verifies the files as distributed together; it is not
a digital signature. Verify the ZIP's release hash with the trusted source
before extracting or running any script. Never run a package you did not
obtain from a trusted source.

## Physical mapped hardware beta

For an authorized off-air device, stop stock UCP and competing gateways, ensure known Auto Save is Off, then run `sh start-decimator-net --hardware-beta SERIAL` or choose option 3. Enter the exact serial locally. Eligible mapped controls are marked hardware beta; their settings are real and may affect output. Record each baseline, verify the physical result, then restore the original value and check it. If readback or restoration fails, stop and report. See [model support](docs/model-support.md) and [test guidance](docs/beta-quickstart.md). Never test persistence, identity, firmware, flash or bank writes.
