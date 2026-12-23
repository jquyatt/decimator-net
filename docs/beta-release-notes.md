# Release notes — decimator-net 0.2.0 hardware beta (b78)

- b78 adds the serial-bound mapped hardware beta path. Explicit opt-in via option 3 or `--hardware-beta SERIAL` permits real candidate register writes for eligible controls, with baseline and register-version checks, same gateway USB lock, readback, and guarded restoration. The standard mode and offline demo remain distinct. Companion beta.2 likewise requires explicit opt-in. No new physical behavior has yet been certified. See model support and quickstart.

This is an **experimental prerelease for community hardware validation**, not a stable 0.2.0 release or full live UCP parity. The new generic controls are in the offline register fixture and Companion fixture workflow.

## Changes
- b77 is a standalone gateway release candidate with a guided local launcher, verified offline wheelhouse, and a prominent operator connection/error indicator. An interactive terminal offers real devices (default choice after the prompt) or a USB-free demo; non-interactive launches require an explicit mode. No administrative package installation is performed.
- b76 simplifies the operator panel: selections and committed text changes apply immediately to the offline fixture and reread the decoded value. No per-row Apply/Restore buttons or fixture labels. Unknown and live read-only states remain disabled.
- b75 standalone web milestone: shared catalog and FixtureSession-backed model-specific tabs, controls, layout selectors, previews and explicit read-only/unknown states. The offline browser test covered 46 priority-model tabs plus two visible layout previews and 15 reversible edits/restores with zero JS exceptions.
- Recognized nonlegacy model identities are now discovered using the same single-owner read-only fleet path. Existing HX V2/LX live panels/API remain distinct; server blocks old routes for unsupported prefixes. Expanded controls were fixture-only in b77; b78 introduces a dedicated opt-in mode.
- The standalone b77 gateway and independently versioned Companion 0.2.0-beta.1 used the b77 report default; the matched b78/0.2.0-beta.2 pair uses the b78 default; optionally bundle the exact artifacts for testers. Companion is maintained in its separate canonical repository. Use its actual candidate version and hash in reports. The b78 candidate is staged separately from the published b77 beta.
- Static UCP 3.0.6 analysis catalogs 616 construction sites, 2,526 inferred interactive occurrences across 30 model prefixes, with zero entirely unmapped occurrences. Some labels, firmware gates, control semantics and live effects remain unverified.
- Broader candidate converter and multiviewer mappings: routing, scaling, test/audio options, overlays, meters, tally, graticules and layout-selection semantics; bounded local layout and preview tools.
- Companion 0.1.74-beta.1 adds fixture actions/feedback, corrected beta documentation and local report preparation with the b74 candidate version. 2,540 offline action round trips and 4,496 feedback definitions across the 30 prefixes in the b73 source checkpoint.
- Local per-model sweep and JSON validation; commands never send reports automatically. Generate synthetic fixtures locally using the [quick start](beta-quickstart.md#2-try-it-without-usb); no real USB capture is required.
- b74 candidate removes bench serials from driver comments and upstream tests, fixes a duplicated upstream test, incorporates the fixture-tested firmware display correction, pins local driver 0.4+decimatornet.3, and clarifies installation and safety. Upstream patch series remains a draft.

## What is not included
There is no new general live USB write support for all models. Existing legacy live HX/LX web behavior is distinct. Firmware updates, factory resets, identity writes, flash programming, layout-bank restoration, and previously unknown or destructive controls are not supported by the new beta workflow. Native firmware gates and hardware behavior need per-revision proof. Use stock UCP for reversible hardware verification only.

## Help us test
We welcome owners of any listed model prefix. Follow the [quick start](beta-quickstart.md), [support matrix](model-support.md) and [hardware reporting guide](ucp-beta-feedback.md); report model prefix and revision, firmware, candidate hash, exact baseline/requested/observed values and restoration result. Report failures and inconclusive cases, not just successes. Never use an active show path. Redact identifiers.

Thank you to Quentin Smith and the decimctl contributors. This is not an official Decimator Design or Bitfocus product.
