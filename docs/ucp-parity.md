# UCP offline parity checkpoint

The [version 1 ledger](evidence/ucp306-parity-v1.json) records candidate controls by prefix.
The source has 30 prefixes and 616 unique construction sites. Counts below are
per-prefix interactive sites after inferred visibility filtering, including shared
callbacks and excluding labels. They are not counts of confirmed visible controls.
Static-only means a candidate mapping exists. Hardware-verified counts a recorded
readback and restore sample on the specified device and firmware only. It does not
establish all values or stock UCP behavior. Unknown includes unresolved actions and
read-only fields without a confirmed mapping. No hardware writes are enabled by the fleet CLI.

| Prefix | Model | Sites | Interactive | Static-only | Unknown | Hardware-verified |
|---|---|---:|---:|---:|---:|---:|
| KPA | 12G-CROSS | 210 | 107 | 107 | 0 | 0 |
| KPB | 12G-CROSS | 210 | 107 | 107 | 0 | 0 |
| MQD | DMON-QUAD | 227 | 116 | 116 | 0 | 0 |
| CLA | MD-HX | 76 | 38 | 38 | 0 | 0 |
| CLB | MD-HX | 76 | 38 | 38 | 0 | 0 |
| CLC | MD-HX | 76 | 38 | 38 | 0 | 0 |
| CLD | MD-HX | 206 | 105 | 90 | 0 | 15 |
| CLE | MD-HX | 206 | 105 | 105 | 0 | 0 |
| LXA | MD-LX | 16 | 8 | 8 | 0 | 0 |
| LXB | MD-LX | 16 | 8 | 8 | 0 | 0 |
| LXC | MD-LX | 16 | 8 | 8 | 0 | 0 |
| LXD | MD-LX | 16 | 8 | 8 | 0 | 0 |
| MQC | MD-QUAD 3 | 229 | 114 | 114 | 0 | 0 |
| CLF | MX-HX | 206 | 105 | 105 | 0 | 0 |
| CPA | MD-CROSS | 165 | 83 | 83 | 0 | 0 |
| CPB | MD-CROSS 2 | 167 | 84 | 84 | 0 | 0 |
| CPC | MD-CROSS 2 | 167 | 84 | 84 | 0 | 0 |
| CPE | MD-CROSS 2 | 167 | 84 | 84 | 0 | 0 |
| MDA | DMON-4S | 223 | 115 | 115 | 0 | 0 |
| MDB | DMON-4S | 223 | 115 | 115 | 0 | 0 |
| MPA | DMON-16SL | 189 | 93 | 93 | 0 | 0 |
| MPB | DMON-16SL | 189 | 93 | 93 | 0 | 0 |
| OAA | MC-DMON-9S | 214 | 103 | 103 | 0 | 0 |
| OBA | MC-DMON-QUAD | 223 | 109 | 109 | 0 | 0 |
| VFA | DMON-6S | 218 | 109 | 109 | 0 | 0 |
| VFB | DMON-6S | 218 | 109 | 109 | 0 | 0 |
| VLA | DMON-12S | 218 | 110 | 110 | 0 | 0 |
| VLB | DMON-12S | 218 | 110 | 110 | 0 | 0 |
| VPA | DMON-16S | 218 | 110 | 110 | 0 | 0 |
| VPB | DMON-16S | 218 | 110 | 110 | 0 | 0 |

## Evidence gaps by prefix

Counts overlap. An inferred label association and an unknown label are tracked separately.
Firmware and hardware evidence apply only to the recorded sample.

| Prefix | Unknown label | Inferred label association | Missing field mapping | Unresolved field meaning | Firmware unverified | Hardware unverified |
|---|---:|---:|---:|---:|---:|---:|
| KPA | 0 | 96 | 0 | 0 | 107 | 107 |
| KPB | 0 | 96 | 0 | 0 | 107 | 107 |
| MQD | 23 | 37 | 0 | 0 | 116 | 116 |
| CLA | 0 | 37 | 0 | 0 | 38 | 38 |
| CLB | 0 | 37 | 0 | 0 | 38 | 38 |
| CLC | 0 | 37 | 0 | 0 | 38 | 38 |
| CLD | 0 | 98 | 0 | 0 | 105 | 90 |
| CLE | 0 | 98 | 0 | 0 | 105 | 105 |
| LXA | 0 | 7 | 0 | 0 | 8 | 8 |
| LXB | 0 | 7 | 0 | 0 | 8 | 8 |
| LXC | 0 | 7 | 0 | 0 | 8 | 8 |
| LXD | 0 | 7 | 0 | 0 | 8 | 8 |
| MQC | 23 | 35 | 0 | 0 | 114 | 114 |
| CLF | 0 | 98 | 0 | 0 | 105 | 105 |
| CPA | 0 | 82 | 0 | 0 | 83 | 83 |
| CPB | 0 | 83 | 0 | 0 | 84 | 84 |
| CPC | 0 | 83 | 0 | 0 | 84 | 84 |
| CPE | 0 | 83 | 0 | 0 | 84 | 84 |
| MDA | 23 | 35 | 0 | 0 | 115 | 115 |
| MDB | 23 | 35 | 0 | 0 | 115 | 115 |
| MPA | 19 | 26 | 0 | 0 | 93 | 93 |
| MPB | 19 | 26 | 0 | 0 | 93 | 93 |
| OAA | 21 | 32 | 0 | 0 | 103 | 103 |
| OBA | 23 | 32 | 0 | 0 | 109 | 109 |
| VFA | 21 | 37 | 0 | 0 | 109 | 109 |
| VFB | 21 | 37 | 0 | 0 | 109 | 109 |
| VLA | 21 | 37 | 0 | 0 | 110 | 110 |
| VLB | 21 | 37 | 0 | 0 | 110 | 110 |
| VPA | 21 | 37 | 0 | 0 | 110 | 110 |
| VPB | 21 | 37 | 0 | 0 | 110 | 110 |

## Remaining gaps

- 12G-CROSS and MD-HX include unresolved audio, color-space and setup callbacks. Firmware gates and physical routing remain unverified.
- CLD meter samples come from the [recorded bench audit](evidence/hx-audio-meter-register-mapping-2026-11-17.json) on firmware 2.0. The raw combination code 0 has no matching stock UCP menu option in the recovered mapping, so that sample is excluded. Unknown baseline values cannot be edited through the strict fixture workflow.
- DMON-QUAD and MD-QUAD 3 need independent validation of window, tally, meter and graticule controls. Layout edits remain offline. Public geometry tests are synthetic and do not establish a physical read or identify a connected unit.
- MD-LX output mode, HDMI type and 3G selection have static candidates. Custom name, persistent settings and physical output behavior remain unverified.
- MC-DMON-QUAD has a tally menu alias under its one-bit mask. The CLI leaves that selector disabled. Remaining families retain unresolved callbacks, labels, dynamic menus and firmware gates in the ledger.
- The layout serializer has additional unnamed fields. Their bit positions are recorded in the schema, with semantic names and device effects still unresolved.
- The [layout column trace](evidence/ucp306-layout-unlabeled-trace.json) links Left X, Right X and Bar Width to buffered fields. Offline catalog edits require a frame mode and a baseline that survives native normalization. The [native column check](evidence/ucp306-layout-columns-check-v1.json) compares 3,350 window records across four modes. The third widget remains unidentified and is exposed as read-only feedback.
- The [unlabeled selector trace](evidence/ucp306-layout-selectors-unlabeled-v1.json) recovers the 8/16/32 menus and the 50–800 menu without assigning unconfirmed headings. All eight unlabeled layout fields are available as read-only fixture feedback.
- The [VFA menu trace](evidence/ucp306-vfa-menu-trace.json) records dynamic format labels and codes. Reference choices beyond Window 1 have unconfirmed menu visibility.
- The [All graticule selector trace](evidence/ucp306-vfa-graticule-all-selectors.json) identifies three selectors sharing a buffered callback. The offline fixture permits uniform known preset baselines only. The [native byte check](evidence/ucp306-vfa-graticule-bulk-check-v1.json) compares all three presets. Mixed and custom baselines stay disabled. Physical effects remain unverified.
- The [layout selector trace](evidence/ucp306-layout-selectors.json) maps Mode, Windows and Layout to the stock read callback. The offline catalog selects supplied records only. Read, Write and Default device commands remain disabled.
- The [tally coordinate trace](evidence/ucp306-tally-coordinates-v1.json) maps Tallies X/Y to 11-bit layout fields. Offline edits accept values that fit the 11-bit field. The stock widget also receives a 100-valued numeric parameter, whose interaction with text entry remains unverified.
- The [tally size trace](evidence/ucp306-tally-size-trace.json) records the displayed size conversion. Offline layout edits support values 1 through 64. Physical rendering remains unverified.
- The [VFA meter, colour and setup trace](evidence/ucp306-vfa-meter-colour-setup-trace.json) records constructor callbacks, register synchronization and model visibility. Auto Save remains disabled. Demo cycle baselines outside the stock menu are rejected.
- The [scaler trace](evidence/ucp306-scaler-read-trace.json) distinguishes SD input and output aspect fields. The aspect preview selectors change local preview geometry. They remain disabled in the hardware-control interface. The [preview trace](evidence/ucp306-kpa-preview-v1.json) supplies local selector choices for the offline fixture.
- The KPA-family fixture computes input, source crop and output bounds from the native mode tables. The [rectangle comparison](evidence/ucp306-kpa-rectangles-check-v1.json) covers 178,920 input/output/aspect/scaling combinations against an isolated ARM helper. Fill bounds may extend outside the output raster. Physical rendering and device behavior remain unverified.
- The [preview synchronization check](evidence/ucp306-kpa-preview-sync-check-v1.json) compares all 256 output selector dispatch cases with isolated stock ARM code. The fixture synchronizes local selectors from the selected input lock and format. Unknown input uses the native fallback index. Out-of-range output selections retain the previous local value.
- The [HDMI range trace](evidence/ucp306-hdmi-range-trace.json) places RGB and YCbCr range bits at 0x30. The [VFA loop trace](evidence/ucp306-vfa-loop-trace.json) limits the HDMI loop groups to MDA and MDB.
- The [VFA HDMI output trace](evidence/ucp306-vfa-hdmi-output-trace-v1.json) maps the four MDA/MDB type and source selectors to shared bytes at 0x20–0x23. The fixture preserves adjacent bits. The fifth source label and hardware behavior remain unverified.
- The [VFA layout aspect trace](evidence/ucp306-vfa-layout-aspects-v1.json) maps HD and SD input aspect selectors to two-bit fields in each staged window. The local fixture preserves other fields and rejects unknown codes. Stock validation can copy staged records across windows. No persistent writes are enabled.
- The [GPI trace](evidence/ucp306-vfa-gpi-trace.json) resolves the visible model flags, numeric menu and full-byte write. Electrical functions and firmware behavior remain unverified, so editing stays disabled.
- The [KPA genlock source trace](evidence/ucp306-kpa-genlock-source-trace.json) shows that the stock radio group is hidden for supported KPA-family models. The former fixture action has been removed.
- The [identity reader trace](evidence/ucp306-identity-reader-v1.json) records decimctl's separate 16-byte EEPROM name read. Optional local EEPROM snapshots provide read-only Companion feedback. The UCP write transport remains unverified.
- The [Custom Name trace](evidence/ucp306-custom-name-trace.json) resolves the staged edit and commit callbacks. Identity storage, wire address and persistence remain unverified, so editing stays disabled.
- The [HDMI input type trace](evidence/ucp306-kpa-hdmi-input-type-trace.json) decodes KPA/KPB packing and colourimetry as read-only status. The legacy panel branch skips this display. The native formatter's aspect result gates it.
- The [Converter format and aspect menus](evidence/ucp306-converter-menus-v1.json) recover the literal CPA/KPA format and aspect choices in constructor order. Selector indices retain the existing register encodings.
- The [Auto Save trace](evidence/ucp306-auto-save-v1.json) records native Boolean writes and bit refresh. Applicable panels expose read-only feedback. Persistence changes remain disabled.
- The [meter span trace](evidence/ucp306-meter-span-v1.json) records the native vertical span calculation and menu indices. Local edits reject values requiring column normalization. The names follow geometry.
- The [overlay position check](evidence/ucp306-overlay-position-check-v1.json) compares the native position clamp across four frame modes. UMD and Status X/Y names follow geometry and widget placement. Local edits require a frame mode and reject values that would be clamped.
- The [Size header trace](evidence/ucp306-layout-size-headers-v1.json) aligns the UMD and Status size selectors with the native Size heading. Local layout fixtures support their three indexed options. Physical units remain unverified.
- The [tally target table](evidence/ucp306-tally-targets-v1.json) records each menu option's stock refresh projection. Index 2 can display Border after refresh. The raw register and fixture selection remain separate.
- The [converter format write trace](evidence/ucp306-converter-format-write-v1.json) shows stock writes the selected masked byte after a change. The offline fixture preserves upper bits. Hardware behavior remains unverified.
- The [test pattern trace](evidence/ucp306-test-patterns-v1.json) identifies 54 CPA/VFA and 58 KPA menu entries. Codes beyond those native menus are rejected. Physical signal generation remains unverified.
- The [test audio trace](evidence/ucp306-test-audio-v1.json) records the exact CPA/KPA SDI and HDMI and VFA menu strings and native full-byte writes of the two-bit index. The offline fixture preserves adjacent bits. Physical audio remains unverified.
- The [converter status trace](evidence/ucp306-converter-status-v1.json) records the legacy MD-HX/MX-HX formatter and the CPA formatter comparison. Read-only status uses the panel-specific native mapping.
- The [KPA status trace](evidence/ucp306-kpa-genlock-status-trace.json) maps SDI, HDMI and Genlock Input Status to read-only feedback. The [format interpreter](../tools/ucp_kpa_format_trace.py) reproduces the pinned ARM helper's full locked-input lookup. Unknown locked formats remain unknown.
- The [firmware display trace](evidence/ucp306-firmware-display-trace.json) shows all three panels reading register bytes 3 and 5 as decimal version components. Other bytes in the driver's 16-bit fields are excluded from the display.
- The [tally write trace](evidence/ucp306-tally-write-trace.json) records the stock full-byte write after masking the menu index. The fixture preserves other bits. The [stock refresh trace](evidence/ucp306-tally-refresh-v1.json) shows that the visible, idle control receives bit 0 only, even where writes accept two bits. The fixture reports the full decoded target and a separate read-only stock projection. OBA's aliased selector has read-only feedback. The [per-model tally table](evidence/ucp306-tally-targets-v1.json) records menu indices and masks. The [native branch evaluation](evidence/ucp306-tally-native-branch-v1.json) checks all eight flag combinations and four index values without executing UCP.
- The [UMD justification trace](evidence/ucp306-umd-justify-trace.json) records the model visibility gate and excludes the hidden transmit command.
- The [layout panel trace](evidence/ucp306-layout-panel-trace.json) distinguishes preview controls, preset parameters and the disabled destructive reset. The [overlay collision check](evidence/ucp306-layout-overlay-overlap-check-v1.json) matches the isolated stock helper on 400 generated layouts. The fixture exposes per-overlay read-only flags. Physical rendering remains unverified.
- The [handler index](evidence/ucp306-handler-semantics.json) contains available decompiler expressions and hashes. Missing decompilations and mask candidates remain explicitly unresolved.

## Evidence and versions

The [local manifest](evidence/ucp-local-manifest.json) identifies one distinct ARM64 executable, SHA-256 `e8f0e1834360defb9ad6702f333d5f9cddbb9aff21627b702222d2025c7ba900`. The app and DMG share that executable. The filename says 3.0.6 and the plist says 3.0.2. Other official versions were not available in the inspected local inventory. Nested, renamed or inaccessible artifacts remain outside that inventory.

The public [synthetic layout fixture](../tests/fixtures/synthetic-layout-4windows.bin) is a fabricated 512-byte payload. Four 960×540 windows decode at (0,0), (960,0), (0,540), (960,540). The SPI pin waveform is generated from that payload in its test; no private capture samples, raw physical configuration or operation IDs are distributed. This validates offline decoding, not physical output or write support.

## One sweep per model and revision

Use each prefix row above as a separate run. Work off air with an approved device and record its firmware, hardware revision, UCP version, serial privately and test setup.

1. Record baseline register reads and independent UCP screenshots or output observations. Keep the original evidence and note unavailable controls.
2. For each safe control, change one setting using the stock UI. Record the label, menu, before/after bytes and adjacent bits. Skip destructive or persistent actions.
3. Independently read back or verify the visible output. Record any mismatch and the exact firmware gate. Mark unsupported and ambiguous fields inconclusive.
4. Restore each changed setting to its exact baseline and independently verify restoration. Stop the sweep if restoration fails. Keep layout bank writes and flash programming out of scope.
5. Submit the prefix, firmware, control, evidence references and result with serials redacted. Only promote a field after reviewing the evidence for that revision.

## Offline reproduction

Run `PYTHONPATH=src:. python tools/ucp_parity_report.py --check` to verify the ledger and this summary. Regenerate both by omitting `--check`. Run `python -m unittest discover -s tests` with the project and decimctl installed. Use `decimator-net --fixture-inspect SERIAL image.bin` for a local register image. Use `decimator-net --fleet-set SERIAL CONTROL VALUE --fleet-fixture image.bin --fixture-output new.bin` to create a changed copy. Existing output files are never overwritten.

Use `decimator-net --control-testable SERIAL --fleet-fixture image.bin` to probe change, readback and exact restoration on independent in-memory copies. A fixture-testable result provides no hardware verification.

The SPI planner produces offline plans only. Flash programming, whole-bank restore, live USB writes and remote service changes are outside this checkpoint.
