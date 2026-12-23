# Raspberry Pi deployment design

> Historical bench device IDs are anonymized aliases. Private network addresses, where shown, are TEST-NET documentation examples. Original records remain private.

## Target

Use a Raspberry Pi 4 Model B with 1 GB RAM as the supported baseline. The
service is headless, uses the Python standard library for HTTP and polling, and
has no database or runtime front-end build. Current runtime measurements were
made on a 4 GB Pi 4 Model B; its service process used about 28–29 MiB RSS while
polling both converters. The 1 GB configuration has not had a separate
memory-pressure run, but is the project's agreed base hardware. Pi Zero
compatibility is optional future work, not a release requirement.

## Process layout

```text
MD-HX + MD-LX
     │ USB through hub
     ▼
decimctl / pylibftdi ── single-owner USB access
     │
     ▼
decimator-net Python service ── static web UI + local HTTP API
     ▲
     │ authenticated LAN / private VPN
Companion host running the decimator-net module
```

- Run one `decimator-net` process on the Pi. Its existing polling thread reads
  both converters serially, and its USB lock serializes reads and writes.
- Keep Companion on the existing Companion host. The module already uses the
  HTTP API, so it does not need USB libraries or Node.js on the Pi.
- Package the static HTML, CSS, and JavaScript with the Python distribution.
  Do not add a database; current status is an in-memory snapshot.
- Start the service with `systemd`, restart it after failures, and send logs to
  journald. The package default poll interval is two seconds. On the active Pi,
  both the device poll and browser snapshot refresh are set to 250 ms; this
  produced a 0.95-second median device snapshot interval during a live test.

## USB and power

Connect both converters through a USB hub; a powered hub is recommended so
they do not depend on the Pi's USB power budget. Use each device's USB serial
as its stable identity. On Linux, install the `libftdi` runtime library
required by `pylibftdi`. The supplied udev rule grants the service group
access to USB devices with vendor ID `215f` and product ID `6000`. Both
converters have been read on Linux as vendor-specific devices with no
`ftdi_sio` kernel driver attached.

## Network boundary

The service binds to loopback by default. Keep that default for local use. Run
`decimator-net-setup-access` to choose a listen address and set a network access
passphrase. The wizard asks for the passphrase twice and stores it in a
mode-0600 environment file; the service reads it at startup without putting it
in a command-line argument. It is base64-encoded in that file; encoding is not
encryption. The passphrase is user-chosen, with no minimum length or complexity
rule, and must use printable ASCII for HTTP header compatibility. Its strength
is the user's choice. The service checks it on every `/api/` read and write;
the static panel remains available so the operator can enter it. The panel
keeps it in the current browser tab session, and the Companion module stores
it in Companion's secret store.

Use the service only on a trusted network path. The passphrase is sent as an
HTTP bearer credential and HTTP does not encrypt it or API traffic. Use a
private VPN such as Tailscale or put the service behind a TLS proxy. Do not
expose the HTTP port directly to the public internet. Authenticated
cross-origin API requests are allowed for a remote Companion host; requests
still need the passphrase.

## Packaging and resource limits

- Install from pinned Python packages in a virtual environment; remove the
  development `PYTHONPATH` checkout from deployment instructions.
- Keep `pylibftdi` and the system `libftdi` ABI as the main native dependency;
  use the Python standard library for HTTP, JSON, threading, and static files.
- Avoid per-poll disk writes. Retain transient status in memory and let
  journald handle service logs.
- For deployment confidence, measure resident memory, cold-start time, USB
  reconnect time, and API latency with both converters attached. An overnight
  soak is optional follow-up, not a release gate.
- Build and document the Pi image from a clean 64-bit Raspberry Pi OS Lite
  installation on a Pi 4 Model B. Pi Zero testing is out of release scope.

## Validation gates

### Start the service at boot

The [systemd unit](../deploy/decimator-net.service) expects the service and
compatible `decimctl` to be installed in `/opt/decimator-net/venv`. Extract the release
bundle on the Pi. It contains the installer and a wheelhouse with the service,
the matching decimctl build, and the Python USB dependency. Stop any existing
user-owned service before starting the system service so only one process owns USB.
From the extracted directory, run:

```sh
sudo apt-get install python3-venv libftdi1-2
sudo ./deploy/install.sh ./wheelhouse
```

The installer creates the dedicated service account and virtual environment,
installs the USB rule and systemd unit, then enables and starts the service.
Reconnect the converters if their USB permissions do not update after the udev
rule is installed.

For remote Companion access, run
`sudo /opt/decimator-net/venv/bin/decimator-net-setup-access`. The wizard asks
for the listen address and a confirmed passphrase, then writes a mode-0600
`/etc/decimator-net/service.env`. There is no passphrase length or complexity
rule. Choose the Pi's Tailnet IP for direct private access, or keep loopback
and use a local tunnel or TLS proxy. Restart the service after setup with
`sudo systemctl restart decimator-net.service`.

### Checks on the Pi

1. Run `deploy/install.sh` from a clean Pi OS Lite image using a wheelhouse
   containing the chosen service and `decimctl` versions and all dependencies.
2. Verify both serials enumerate, read, and recover after USB disconnect/replug.
3. Confirm only one process owns the USB devices and writes still read back.
4. Exercise the web panel locally and Companion remotely over the authenticated
   private-network path, including wrong-token and missing-token rejection.
5. Measure memory, poll drift, endpoint latency, and behavior under repeated
   network and USB interruptions.

### Pi 4B smoke check (2026-11-17)

A Raspberry Pi 4 Model B Rev 1.2 running Debian 13 arm64 (Python 3.13.5,
approximately 3.7 GiB RAM) was reached over SSH without a monitor. Both
converters enumerated through a USB 2 hub as `215f:6000` vendor-specific USB
devices with no kernel driver attached. Their USB nodes initially had mode
`0644` and owner `root:root`; a temporary `plugdev` group/mode adjustment was
needed for libusb access.

The offline `decimator-net` 0.1.0, `decimctl` 0.4, and `pylibftdi` 0.24.2
wheels installed successfully into a temporary user-owned virtual environment.
`decimctl list` found MD-HX `CLD001` and MD-LX `LXA001`. Read-only status
calls succeeded for both: HX firmware 2.0 with HDMI locked at
`3G-A 1920x1080p60`, and LX firmware 1.1 with HDMI locked at
`HD 1920x1080i59.94`. A Pi-hosted service write enabled HX Red 100% TPG
(pattern 22); fresh readback confirmed it and the LX HDMI input stayed locked.
TPG was then disabled and pattern 0 restored, with a final matching readback.
No settings were left changed.

The packaged web service then ran as the SSH user, bound to loopback on port
8765. Via an SSH tunnel, `/api/status` returned both devices online with no
discovery error for 10 consecutive polls over 18 seconds, and the web page
returned HTTP 200. A further 20 status requests all returned HTTP 200 with
both devices online and no discovery errors; median endpoint time was 11.16
ms, p95 21.81 ms, and maximum 42.28 ms. The service process used 27,524 KiB
resident memory (259,756 KiB peak virtual memory at the sample). This verifies
ARM64 wheel installation, Linux libusb discovery/read access, and basic
web-service operation on a Pi 4B.

Both existing Companion module 0.1.45 connections were temporarily pointed at
the Mac's `http://127.0.0.1:18765` SSH tunnel to the Pi service. The MD-HX and
MD-LX variable pages both reported `online=yes`, confirming Companion status
polling through the Pi-hosted service. No Companion control action was
triggered during this check. Restore the connections to the Mac service URL
when returning the USB connections to the Mac, or keep the tunnel active while
the Pi service is in use.

This was a smoke check on a 4 GB Pi 4 Model B. It does not directly measure
memory pressure on the 1 GB baseline. The systemd unit, persistent udev rule,
service account, boot startup, authenticated Tailnet access, Companion
connection to the Pi, USB reset recovery, control writes, and resource usage
have since been checked on the Pi 4B development setup. The temporary
user-owned environment and service are separate from the documented
`/opt/decimator-net` system installation.

On 2026-11-17, the current `decimctl` and `decimator-net` checkouts were copied
to temporary directories and their unit suites ran in the Pi's existing Python
environment: 39 `decimctl` tests and 29 `decimator-net` tests passed. They use
fake devices and local test servers; they did not send commands to the attached
converters. A read-only check afterward confirmed the service stayed active and
both converters remained online with no discovery error.


Subsequent deployment history is retained privately. This public document does not establish a new-model beta production deployment.
