<p align="center"><img src="src/decimator_net/static/squashed-spider.svg" width="180" alt="decimator-net mascot"></p>

# decimator-net

Control and monitor Decimator video converters from a browser or Bitfocus Companion, using a small local USB-to-HTTP gateway instead of carrying the official UCP application to every control station.

**Unofficial project.** Not affiliated with Decimator Design or Bitfocus.

```text
Decimator device(s) ← USB → decimator-net ← HTTP → Browser / Companion
                            one USB owner
```

## Current hardware beta

| What works in b78 | What is still experimental |
| --- | --- |
| Existing MD-HX V2 and MD-LX web controls and documented legacy API | Serial-bound candidate mapped hardware writes require explicit opt-in |
| Discovery and candidate status reads on recognized, driver-mapped prefixes | Six catalog prefixes currently lack driver mappings; exact firmware and hardware behavior vary |
| Model-specific offline browser and Companion controls using synthetic registers | A fixture round trip proves local decoding and restoration, not physical video output |
| Local multiview layouts, converter preview geometry, and hardware-test report generation | Live layout-bank access, persistent settings, identity writes, firmware and factory reset are outside the beta workflow |

The offline catalog covers **30 model prefixes**. See the [model support matrix](docs/model-support.md) for the distinction between a catalog entry, a driver mapping, an existing live endpoint, and recorded hardware evidence. Do not treat this as full UCP parity or an approved production build.

The current public gateway prerelease is **[0.2.0b78](https://github.com/jquyatt/decimator-net/releases/tag/v0.2.0b78)**; the matched, independently released Companion module is **[0.2.0-beta.2](https://github.com/jquyatt/companion-module-decimator-net/releases/tag/v0.2.0-beta.2)**. The gateway works on its own, and the Companion module is optional. A convenience ZIP bundles both for testers. New candidate hardware writes require explicit opt-in and are for authorized off-air testing only.

## Public beta downloads

| Artifact | Purpose |
| --- | --- |
| `decimator-net-0.2.0b78-gateway.zip` | Canonical standalone gateway. Use the web panel without installing Companion. |
| `companion-decimator-net-0.2.0-beta.2.tgz` | Independent Companion module archive, versioned in the separate [module repository](https://github.com/jquyatt/companion-module-decimator-net). Requires a reachable gateway. |
| `decimator-net-b78-companion-0.2.0-beta.2-testers.zip` | Optional convenience bundle containing the exact matched gateway and Companion module. |

Download the gateway (or optional tester bundle) from the [gateway release page](https://github.com/jquyatt/decimator-net/releases/tag/v0.2.0b78) and the separate module from the [Companion release page](https://github.com/jquyatt/companion-module-decimator-net/releases/tag/v0.2.0-beta.2).

## Try it without hardware

Extract the standalone gateway ZIP (or the optional tester convenience ZIP). In Terminal, change to the extracted directory and run:

```sh
sh start-decimator-net
```

In an interactive terminal choose **1. Connect real devices (default)** or **2. Try demo mode (no USB)**. Choose **3. Hardware beta** to test mapped controls on one exact serial, off-air only. Enter chooses 1. For a hardware-free first look, choose 2. The launcher then verifies the bundle, creates a separate environment and starts the selected mode on loopback. Choose real devices only for authorized off-air equipment. `--demo`, `--live` and `--hardware-beta SERIAL` skip the menu; without either flag a non-interactive launch fails clearly. Add `--check` for setup/loader preflight without starting a server or opening USB. Ctrl+C stops the launcher.

For manual installation or development, install the matched gateway and dependency wheels in a separate Python environment, from the extracted wheelhouse's parent directory:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-index --find-links wheelhouse 'decimator-net==0.2.0b78'
python -m pip check
```

Create a harmless fabricated register fixture; no UCP capture or device is required:

```sh
python -c 'from pathlib import Path; p=Path("demo-MQD001.bin"); p.open("xb").write(b"GW" + bytes(510))'
decimator-web --host 127.0.0.1 --port 18765 --image MQD001=demo-MQD001.bin
```

Open **http://127.0.0.1:18765**. The offline banner confirms that no USB device is opened. Change an enabled menu, read the resulting value and select its previous value to restore it. Disabled or unknown fields stay unavailable. Stop with Ctrl+C. The original fixture file is never modified.

See [installation and troubleshooting](docs/beta-quickstart.md) for checksum verification, macOS/Linux USB dependencies, multiple fixture devices, layout examples, Companion setup and authorized live connection guidance. Python 3.10 or newer is required; native FTDI/USB libraries are needed for physical device access, not for the offline demo.

## Help validate the hardware beta

If you own one of the listed models, your hardware may help confirm a candidate mapping. Start with read-only discovery. To test actual mapped controls, use `sh start-decimator-net --hardware-beta SERIAL` (exact full serial locally; only the three-letter prefix in reports), or choose option 3. Check known Auto Save is Off in stock UCP if present, close UCP and all other device owners, then test one setting, verify independent physical behavior, and restore the original value. Do not use on-air. Use the [safe hardware sweep](docs/ucp-hardware-sweep.md) and [reporting guide](docs/ucp-beta-feedback.md) on off-air equipment you have permission to test.

Report the three-letter model prefix, hardware revision, firmware, wheel version/hash, baseline, requested value, independent result and exact restoration. Never share full serial numbers, passphrases, raw EEPROM or unredacted captures. Report limitations and failures as readily as successes.

## Documentation

- [Install, demo, Companion, troubleshoot](docs/beta-quickstart.md)
- [Model support matrix](docs/model-support.md)
- [Release notes](docs/beta-release-notes.md)
- [Static UCP evidence and remaining gaps](docs/ucp-parity.md)
- [Legacy HX/LX controls and historical verification](docs/control-coverage.md)
- [Hardware sweep and feedback](docs/ucp-hardware-sweep.md) · [JSON report guide](docs/ucp-beta-feedback.md)
- [Development and upstream driver patch series](docs/development.md)

Only one application may own a physical device's USB interface: close stock UCP, competing gateways and USB forwarding clients before connecting. The HTTP service defaults to loopback. For separately authorized remote operation, restrict it to a trusted private network or TLS; do not expose unencrypted HTTP to the public Internet.

## License and acknowledgments

Apache-2.0. The separate Companion module uses MIT. Thanks to Quentin Smith and the [decimctl contributors](https://github.com/quentinmit/decimctl). Official UCP applications and vendor installers are not distributed here; obtain them independently from Decimator Design.
