# Project TODOs

- [x] Rebrand the web interface as unofficial: remove the Decimator logo and
  `www.decimator.com` URL, add a placeholder picture of a squashed spider, and
  label the interface as unofficial.
- [x] Verify the web panel's focused-control refresh fix in a browser. On
  2026-11-18, `app.js` was changed to hold the scheduled status refresh while a
  form field is focused or a native select menu is open, then allow a redraw
  after a selection, cancellation, or focus change. The script passed
  `node --check` and was deployed to the Pi without restarting the service; the
  served file hash matches the workspace. After reloading, the user reported
  that the page was “looking good so far,” confirming the UI fix in the live
  browser.
- [x] Match the web panel's refresh and the Pi service polling at 250 ms. The
  service interval was tested at 1.0, 0.5, 0.25, and 0.1 seconds; both
  converters stayed online with no API or USB discovery errors. At 250 ms, a
  30-second test produced 0.95-second median snapshots using 12.6% of one CPU
  core and about 27 MiB RSS. A 60-second 100 ms test produced 0.84-second
  snapshots using 14.8% of one core. The Pi now runs at 250 ms, and the panel
  polls the cached snapshot at the same cadence. After deployment, a 15-second
  read-only check measured 0.95-second median snapshot gaps, 3.28 ms median
  HTTP response time, and no device or API errors. The app script hash served
  by the Pi matches the checkout. The package default remains two seconds for
  other installations.
- [x] Protect the HTTP API with a configurable bearer token before allowing a
  non-loopback bind; pass the token through the web panel and Companion secret
  configuration. Pi/VPN deployment is verified below.
- [x] Let the user choose and confirm the API access passphrase, then configure
  the service, web panel, and Companion to use it as the shared credential.
  Passphrase strength is the user's choice, with no minimum length or complexity
  rule; the setup explains that HTTP still requires a trusted network or
  TLS-protected path. The setup wizard writes a mode-0600 environment file, and
  automated checks cover confirmation mismatch, short user-chosen values, ASCII
  handling, and file permissions. On 2026-11-17 the user ran the wizard on the
  Pi and restarted the service, which listens only on Tailnet address
  `192.0.2.10:8765`; an unauthenticated request returned HTTP 401 and the
  authenticated web panel showed both converters. Companion v0.1.49 reads the
  credential from Companion's secret store. A live Connections page check on
  2026-11-17 showed both MD-HX and MD-LX enabled and OK over Tailnet; the live
  MD-LX variables showed HDMI locked at HD 1920x1080i59.94. This verifies the
  current Companion/Tailnet path. On 2026-11-18, an authenticated SSH/API
  check again found the service active, no USB discovery error, both
  converters online, and both
  HDMI and SDI inputs locked at HD 1920x1080i59.94. Companion's local
  connections API showed the enabled MD-HX and MD-LX decimator-net connections
  in `OK` state. An unauthenticated Tailnet API request returned HTTP 401. A
  fresh read-only SSH check on 2026-11-18 confirmed the user service remains
  active and enabled, bound to `192.0.2.10:8765`, with zero systemd
  restarts. The static panel returned HTTP 200, an unauthenticated status API
  request returned HTTP 401, and the Pi-served `app.js` hash matched the
  checkout. The service process used about 29 MiB RSS on the 4 GB Pi 4B. A
  read-only USB enumeration check also found both `215f:6000` converters
  present with `root:plugdev` ownership and mode `0660`; it did not open or
  claim either device.
- [x] Set the release baseline to a Raspberry Pi 4 Model B with 1 GB RAM, as
  agreed with the user. The active development host is a 4 GB Pi 4B; its
  service is enabled at boot, both converters recover after USB resets, and
  sustained polling has remained healthy. The process used about 29 MiB RSS.
  The 1 GB model has not had a separate memory-pressure run, which is not a
  release gate. See [the deployment design](pi-zero-design.md).
- [x] Audit and verify the built-in **Observed MD-HX defaults** profile from
  the manual UCP Load Defaults operation on 2026-11-14. The 77-step profile
  and the 2026-11-17 pre-test backup are preserved in
  [the defaults profile](profiles/md-hx-post-load-defaults-2026-11-14.json)
  and the pre-test backup (private archived evidence).
  On 2026-11-17, applying the defaults profile reported 77 successful steps;
  a fresh export matched all 77 bundled steps exactly. Applying the saved
  pre-test profile also reported 77 successful steps, and a fresh export
  matched all 77 backup steps exactly. The TBS preview showed the program
  picture and HX UMD afterward. This verifies mapped profile replay and exact
  rollback; it does not invoke or implement native Load Defaults. Keep the
  native reset action unmapped unless a public or otherwise authorized command
  source is found. See [profile format](config-profile-format.md) and
  [the Load Defaults record](evidence/hx-load-defaults-2026-11-14.json).
  On 2026-11-18, the user invoked native Load Defaults on both converters in
  UCP. Fresh post-reset exports are saved for the HX (private archived evidence)
  and LX (private archived evidence). The HX export has
  77 steps and exactly matches the previously observed-defaults profile. The
  LX's one mapped setting is Output Mode `Auto Select` (code 0), changed from
  code 3. Both converters returned online after reconnecting to the Pi. The
  HX preset was already bundled; the LX preset is now included in the web
  package and exposed in both Setup and Companion for review before application.

## Local source verification (2026-11-18)

Using Python 3.11 and a temporary `pylibftdi` install under `/private/tmp`, the
current service suite passed 30 fake-device tests and the current `decimctl`
suite passed 45 register-buffer tests. The Companion module TypeScript build
also passed. These checks did not open the converters; the temporary test
dependency was removed afterward.
