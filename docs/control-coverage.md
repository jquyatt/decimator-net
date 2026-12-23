# MD-HX and MD-LX control coverage

> Historical bench device IDs are anonymized aliases. Private network addresses, where shown, are TEST-NET documentation examples. Original records remain private.

This is historical legacy HX/LX coverage, not the b76 model-aware fixture panel or the current live-support matrix. See [current model support](model-support.md) for prefix gates.

This matrix tracks the web panel and Companion module against the public
hardware documentation and the controls currently implemented in `decimctl`.
It does not use UCP application internals as an evidence source.

Controls whose write format is not documented publicly remain unmapped. UMD
text is mapped from a front-panel observation and the public `decimctl` read
path; no UCP binary internals are used for this mapping.

## Manual menu inventory

The MD-HX V2.0 operating manual (obtain from Decimator Design)
lists nine main menus. Input Status is implemented as read-only status. Across
the remaining menus, 81 of the 82 listed configurable entries have web controls
and Companion actions. The single omitted entry is **Setup → Load Defaults**;
the built-in profile is a replay of mapped values and does not invoke that
native reset. The eight configurable-menu counts are Control 9, Scaling/TPG
10, Aspect 4, Audio 12, Audio Meters 16, Graticules 18, Text Overlays 9, and
Setup 4. Firmware maintenance is outside the operating-menu inventory and
project scope.

| Device menu | Current implementation | Remaining work |
| --- | --- | --- |
| MD-HX Input Status | Reads SDI/HDMI lock and signal format through `decimctl`; the web panel and Companion expose status. The USB EEPROM custom name is shown when supported by the installed `decimctl`, matching UCP's read-only Status field. Current live HX and LX readings are recorded below. | Check additional input formats and lock transitions with more sources. |
| MD-HX Control | Output source, HDMI output type, scaler source/reference, overlay target, 3G level, Output 1 loop, and No Signal colours have service endpoints and Companion actions. All enumerated values passed live write/readback and were restored. The HDMI output was visually checked through all three sources: direct HDMI IN kept the program but omitted the scaler-targeted UMD; direct SDI IN passed the program when HX SDI OUT was temporarily set to `HDMI IN` and the LX to `SDI to HDMI and SDI`; Scaler/TPG restored the UMD. In the original crossed-SDI patch (HX SDI OUT `SDI IN`, LX `HDMI to HDMI and SDI`), selecting `SDI IN` produced `NO SIGNAL` on the TBS preview despite reported HX SDI lock; restoring Scaler/TPG restored the picture. The SDI output was also capture-checked with `HDMI IN` and `Scaler / TPG` as its sources through LX SDI pass-through. | Investigate the condition-specific `NO SIGNAL` result in the original crossed-SDI patch and why the LX SDI input unlocks after restoring the original output mode. |
| MD-HX Scaling/TPG | Output format, PSF, horizontal filter, motion detect, flips, TPG enable/pattern, and test audio are exposed. Black and Red TPG output were capture-confirmed. All 58 pattern codes passed live readback while TPG remained Off, and the initial pattern was restored. All 41 scaler formats, PSF modes, flips, and test-audio codes passed live readback and were restored. All five horizontal-filter choices and motion-detect values 0, 1, 31, 32, 33, 511, 512, 1022, and 1023 passed live write/readback and were restored. On the Raspberry Pi 4B arm64 host, a web-service TPG write set Red 100% (code 22), verified fresh readback, then restored TPG Off/code 0. On 2026-11-17, the web panel changed the scaler from 1080i59.94 (code 13) to 720p50 (code 6); the TBS preview retained the program and UMD, and both LX inputs locked at 720p50. Restoring code 13 returned both LX inputs to 1080i59.94; a fresh 77-step export matched the saved HX profile exactly. | Visually confirm the remaining patterns and scaler formats on capture; compare filter and motion-detect behavior with moving content. |
| MD-HX Aspect | All four Aspect menus have labeled web selects, Companion actions, and fresh register readback. The web Aspect page also has an illustrative input-to-output framing diagram driven by the detected input mode, scaler output mode, and selected image-aspect options. UCP calls OUT IMAGE ASPECT code 0 “Fit (Letter/Pillar Box or Anamorphic)”; the web select now uses that wording for the same code. IN/OUT IMAGE share one byte with independent bit masks. On 2026-11-17, temporary Companion actions changed SD IN and SD OUT ASPECT from 4:3 (code 0) to 14:9 (code 1), IN IMAGE from `Input` (code 0) to `4:3 (1.333)` (code 1), and OUT IMAGE from code 0 to `AN or CC` (code 1). Fresh readback confirmed each write; Companion actions restored all four codes to 0, and each temporary button was cleared. The TBS SRT feed showed the IN IMAGE change from a full-width picture to a centered 4:3 picture with side bars, then returned to full width after restoration. A read-only visual check of the Pi-served Aspect page showed the diagram rendering both current HD 1920x1080i59.94 frames with 16:9 framing and the selected Fit output option; no settings were changed. | Live readback is verified for all 28 IN IMAGE and six OUT IMAGE choices. Repeat the visual comparison with a source whose image ratio differs from the forced 4:3 setting, especially to distinguish 16:9 and Stretch. SD input and output codes 0–2 each passed live write/readback. Verify SD framing with an SD source and confirm the remaining visible UCP labels. |
| MD-HX Audio | All four HDMI and eight SDI output audio-pair assignments are exposed as selects and Companion actions. All nine source values, including Off, passed live write/readback for every output pair; original assignments were restored. | Confirm routed program audio audibly for representative pair sources. |
| MD-HX Audio Meters | Group enables, style, combination, transparency, scale, ballistics, reference level, thresholds, bar thickness, and margin are exposed. User confirmed the meter appeared with test tone enabled. Every choice for the four group enables, style, combination, transparency, scale, bar scale, bar and float ballistics, and reference level passed live write/readback on the HX; all values were restored to the captured baseline. Thresholds, bar thickness, and margin boundaries were also exercised and restored. On 2026-11-17, temporary Companion actions enabled meter group 1 while the existing program audio was playing. Five video-only stills from the TBS SRT feed showed the stereo bars varying from idle to about −30 to −40 dBFS. A separate Companion action changed the meter style to Horizontal Bars; the feed showed the meters across the top with active stereo bars. During a later check with the current program feed, two channels visibly moved around −24 to −26 dBFS with the HX's test-audio outputs Off. Further temporary Companion actions visually compared all four combinations: None (code 0) showed the scale without bars or float markers; Bar Only (code 1) showed the scale and active stereo bar lengths without numeric float readouts; Float Only (code 2) showed level markers without bar lengths; and Bar and Float (code 3) showed both. Each selection had fresh service readback. Companion restored Vertical Bars and group 1 Off; both test-audio outputs remained Off and each temporary button was cleared. At 11:27 PM CST on 2026-11-17, the Tailnet web panel temporarily enabled Group 1 with program audio running; the TBS preview showed active green vertical bars. A fresh readback confirmed Group 1 restored Off, and the final preview showed the program picture and UMD without meter bars. | Compare the meter scale labels against the on-device display under a measured source signal. |
| MD-HX Graticules | Safe Action, Safe Title, Centre Cross, all colors, all eight geometry fields, and all three observed aspect actions have web controls and Companion actions. All four 25-choice color menus passed live write/readback and were restored. On 2026-11-17, a temporary Companion Safe Action toggle enabled the overlay. The TBS SRT feed showed its red boundary at the configured 5% margins after temporarily changing the Safe Action color to Red (Transparent 0%). Companion restored the original White (Transparent 25%) color and turned Safe Action Off; readback and a final SRT still confirmed restoration. The temporary button was cleared. A separate web-panel check enabled Safe Title with its existing White (Transparent 25%) color and 5%/95% bounds; the TBS preview showed a faint horizontal line near the top of frame. Restoring Safe Title Off removed the line, and readback confirmed Off with the original color and bounds intact. A Centre Cross check showed the pale default hard to see over this source; setting CC Color temporarily to Red (Transparent 0%) made the cross clearly visible in the TBS preview. CC Color was restored to White (Transparent 25%), Centre Cross was returned to Off, and readback confirmed both original values. The Companion Centre Cross action was also run live: its variable read `yes` after enabling and `no` after disabling. The temporary button was cleared, and the final TBS preview showed the cross gone. Outside SA Color was visually checked with Safe Action On: Red (Transparent 0%) produced a solid red field outside the 5%/95% frame while preserving the picture inside. Safe Action was turned Off and Outside SA Color restored to None; readback and the final TBS preview confirmed the original settings and picture. | Confirm actions under additional signal/aspect combinations. |
| MD-HX Text Overlays | Input-format banner, UMD enable, up-to-16-character UMD text, printable ASCII glyphs, palette, and No Signal foreground/background controls are exposed in the web panel and Companion. User confirmed an overlay appeared on capture. A host-USB write/readback confirmed shorter labels are stored in the fixed 16-byte field with trailing spaces. A front-panel test containing a NUL byte was reflected by both the service and Companion; QuickTime showed only the visible prefix. Replacing that NUL with a double quote left all later bytes in place and revealed the suffix in QuickTime and Companion. The full printable ASCII range has since been checked on the live capture. All UMD, input-format banner, and No Signal palette values passed live readback and were restored. At 11:31 PM CST on 2026-11-17, UMD foreground code 24 (`None`) removed the text glyphs in the TBS preview while leaving the configured 50% black background strip visible. Restoring code 22 (`Yellow (Transparent 0%)`) restored the visible UMD text and was confirmed by fresh readback and the TBS preview. At 11:32 PM CST, the complementary background code 0 (`None`) kept the yellow text visible and removed the strip. Restoring code 1 (`Black (Transparent 50%)`) restored the strip, confirmed by fresh readback and the TBS preview. | Measure exact palette compositing against a uniform capture; investigate characters outside printable ASCII if the front panel supports them. |
| MD-HX Setup | Auto Save, LCD Off Time, and Back to Status Time are exposed. The web panel and Companion can export and apply decimator-net JSON profiles. A visible UCP 3.0.6 Load Defaults operation was tested on the HX; its observed effects are recorded below. | The factory-reset trigger is not mapped: `decimctl` has no reset method, and UCP internals/USB command capture are outside the evidence used here. Find a public or otherwise authorized command source before exposing a destructive reset action. |
| MD-LX | Output mode and status are exposed in the web panel and Companion; all four modes were verified with live readback under SDI-only, HDMI-only, and simultaneous input loss. Capture output was checked for the two single-input-loss cases. | Compare video behavior under simultaneous loss on capture. |

On 2026-11-18, a temporary Companion 0.1.49 action set MD-HX UMD foreground
to `None` (code 24). The web panel read back code 24, and the TBS preview
showed that the text glyphs disappeared while the configured 50% black
background remained. The same Companion action then restored `Yellow
(Transparent 0%)` (code 22); the web panel read back code 22 and the text
returned in the TBS preview. The background stayed at code 1 throughout. The
temporary action was removed, and its previously empty Companion slot is empty
again.

Genlock is out of scope for the tested MD-HX V2. The official V2 manual's
menu list and Control submenu do not include Genlock, and the public
`CPA_HX_V2_Registers` layout in `decimctl` has no Genlock field. Its
similarly named enum belongs to the separate KPA register layout.

## Companion action route audit

A source-level comparison on 2026-11-18 matched every one of the service's
54 accepted device-control POST routes to a request path in the Companion
module. There were no service controls without a Companion route and no
Companion control paths absent from the service allowlist. This confirms
route coverage only; the menu matrix above records the separate live
write/readback and visual checks.

## UMD character observation

On 2026-11-14, the user edited the HX UMD field from its front panel. The
service and Companion both read the resulting 16 bytes as
`30 5f 60 00 20 27 60 2a 2c 35 44 45 53 49 47 4e`. Companion's variable
contained the NUL at byte 4, which appeared blank in its rendered value. With
the HX routed through its scaler and UMD temporarily enabled, QuickTime showed
the Mac desktop and only the visible prefix before the NUL. This is consistent
with NUL terminating the displayed text; it does not establish that NUL is a
printable glyph. The original routes and UMD-off state were restored, while the
user's edited text was preserved.

In a follow-up front-panel check, the user advanced the first character from
`0` to `1`. The stored UMD bytes changed only at offset `0xc0`, from `0x30` to
`0x31`; the other 15 bytes matched the earlier readback. QuickTime showed the
yellow `1` over the Mac desktop, with the existing video route and UMD enable
left intact. This confirms storage and visible rendering for these two digit
choices.

The next one-step change advanced that same character from `1` to `2`. Byte
`0xc0` changed from `0x31` to `0x32`; the remaining 15 text bytes and output
routing stayed the same. QuickTime showed the yellow `2` over the Mac picture.
Companion's live `umd_text`, `umd_text_bytes_hex`, and `umd_text_escaped`
variables updated together. Its raw-byte variable showed
`32 5F 60 00 20 27 60 2A 2C 35 44 45 53 49 47 4E`, and the escaped-text
variable exposed the NUL as `\x00`.

The user then advanced the same first character from `2` to `3`. Only byte
`0xc0` changed, from `0x32` to `0x33`; the remaining bytes and routing stayed
unchanged, and QuickTime showed the yellow `3`. This third digit check confirms
the same mapping but adds no new encoding rule, so the digit sequence is no
longer being checked one step at a time.

The user then advanced the fourth character from NUL to the next visible
character, a double quote. The 16-byte field stayed fixed-length: only offset
`0xc3` changed (`0x00` → `0x22`), while the following bytes remained in place.
QuickTime then showed the double quote and the remaining suffix through
`5DESIGN`. This confirms the NUL had terminated display rendering; it had not
deleted the later characters from storage.

The public MD-HX V2 operating manual (printed p. 17) explains the front-panel
text editor but does not include a character repertoire table. A later live
capture check verified every printable ASCII glyph; characters outside that
range and any additional front-panel glyphs remain unknown.

A read-only status snapshot on 2026-11-16 at 21:12 UTC showed UMD enabled,
with the overlay target set to Scaler and the fixed-width text bytes still
stored as `33 5f 60 22 20 27 60 2a 2c 35 44 45 53 49 47 4e`. This records the
current register state only; it does not confirm how the complete string looks
on the capture output.

At 5:53 PM local time on 2026-11-16, QuickTime's Blackmagic capture showed the
Mac desktop through the HX with its yellow UMD overlay visible, including the
stored suffix ending in `5DESIGN`. This confirms the current output route and
that the text after the former NUL remains visible; no settings were changed.

The public manual lists UMD foreground choices in menu order. Visual checks
against a white HX test pattern show the register codes are shifted relative to
the original `decimctl` tuple: raw code 0 rendered Black (Transparent 50%), and
raw code 16 rendered Black (Transparent 0%). The user previously saw raw code
21 as pink; raw code 22 rendered yellow and raw code 23 rendered white. These
landmarks support rotating the 24 color entries ahead of `None`, and
`decimctl`'s foreground option tuple now follows that raw-code order. In a
later live capture check, selecting the web panel's `None` foreground entry
(code 24) still rendered the UMD glyphs in near-black; it did not suppress the
text. The prior Yellow (Transparent 0%) foreground was restored and read back.
Compare the same choice from the front panel to confirm the native menu label
and measure palette compositing against a uniform capture.

On 2026-11-16, the web panel set HX UMD foreground to `Cyan (Transparent 0%)`
(menu code 19). QuickTime's Blackmagic capture showed the stored text in cyan
over the Mac picture. The setting was restored to `Yellow (Transparent 0%)`
(menu code 22); the web panel read back code 22 and QuickTime showed the yellow
overlay again. This verifies the Cyan label-to-register mapping and its visible
rendering. It does not establish exact compositing percentages for the other
palette entries.

On 2026-11-16, the Blackmagic capture input was used to compare UMD background
register values against a white 100% HX test pattern with the foreground set to
Black (Transparent 0%). Raw codes 0–7 produced no visible band. Codes 8–15
rendered gray/black, blue, green, cyan, red, magenta, yellow, and white (white
is not visible against the test image). Codes 16–23 repeated that color order;
code 24 rendered black. The official MD-HX V2 manual's Background menu lists
None followed by 24 entries in three groups of eight colours (printed p. 17:
https://decimator.com/specs/MD-HX_HARDWARE_MANUAL_FV2.0.pdf). Together, the
manual and output observations support menu choice 0 → raw 0 and menu choices
1–24 → raw 8–31. `decimctl` and the service now accept menu-choice indexes and
translate them to the raw register values; status and Companion raw-code
variables continue to expose the actual register byte. In a live capture check
at 16:27 local, selecting menu choice 24 (`White (Transparent 0%)`) produced
the expected solid white band; the service verified the write, and the
subsequent read-only status snapshot showed raw background code 8 and menu
choice 1 after restoring `Black (Transparent 50%)`. This confirms menu choice
24 → raw 31. A follow-up live capture check tested menu choices 18–23 in order:
Blue, Green, Cyan, Red, Magenta, and Yellow, each labelled `Transparent 0%`.
The capture showed a solid band in each corresponding colour; service
readbacks matched raw codes 25–30 and menu indexes 18–23. Together with the
white check, this confirms the complete final group (raw 24–31) and its opaque
rendering. The original foreground code 22, background code 8, TPG-off state,
and Mac picture with the yellow UMD overlay were restored and read back.
In a separate comparison, menu choice 9 (`Black (Transparent 25%)`, raw 16)
rendered a visibly darker band than menu choice 1 (`Black (Transparent 50%)`,
raw 8), consistent with the labels. The service verified each value, and menu
choice 1 was restored. This confirms the relative opacity of these two black
choices; exact compositing percentages for the first two colour groups still
need measurement against a uniform source. A follow-up capture sweep checked
the entire 25% group: menu choices 9–16 rendered Black, Blue, Green, Cyan, Red,
Magenta, Yellow, and White, with readbacks at raw codes 16–23. White was hard
to distinguish against the white TPG, so choices 8 (`White (Transparent
50%)`, raw 15) and 16 (`White (Transparent 25%)`, raw 23) were compared again
against the Black TPG. The 50% choice produced a medium-gray band and the 25%
choice a brighter near-white band. The original background choice 1/raw 8,
SMPTE HD Bars TPG pattern, and TPG-off state were restored; the Mac picture,
UMD text, foreground, and both converter connections were verified afterward.

The `decimctl` setter accepts printable ASCII. A direct write/readback of
`[\\]^` matched the requested bytes; this confirms storage only, not each
glyph's appearance. On 2026-11-16, a live QuickTime capture was available and
used to inspect the HX overlay while the complete printable ASCII range
(`0x20`–`0x7e`) was written in batches of at most 16 characters through the
web panel. Each batch read back exactly and its visible glyphs appeared on the
capture, including punctuation and lower-case letters. The original 16-byte
UMD text was restored exactly (`33 5f 60 22 20 27 60 2a 2c 35 44 45 53 49 47
4e`), as were the original foreground/background values and TPG-off state. A
bullet (`•`) is rejected by the setter before any write, so extended
characters and the full front-panel repertoire remain unverified. The web
panel and Companion currently expose printable ASCII input.

## Additional live visual checks

### HX HDMI output route

On 2026-11-17, a temporary Companion action changed HX HDMI OUT from `Scaler /
TPG` to `HDMI IN`. The TBS Overlay-page preview kept the program picture but
lost the HX UMD, which targets the scaler. The LX HDMI input stayed locked at
1080i59.94. Restoring `Scaler / TPG` restored the UMD in the preview. Fresh
service readback confirmed the original route, HX and LX online, no discovery
error, UMD On, and TPG Off; the temporary Companion button was cleared. This
visually distinguishes direct HDMI routing from the scaler path.

On 2026-11-18, the same temporary action routed HX HDMI OUT to `SDI IN`. The
HX SDI input was unlocked, so its HDMI output lost the picture and the LX HDMI
input also lost lock. Both converters remained online with no device error.
Restoring `Scaler / TPG` returned the HX output to the 1080i59.94 program feed
and restored LX HDMI lock. The TBS Overlay preview then showed the program and
the HX UMD again. The temporary Companion button was cleared.

On 2026-11-18, a temporary Companion button routed HX SDI OUT from `HDMI IN`,
set the LX to `SDI to HDMI and SDI`, and routed HX HDMI OUT from `SDI IN`. This
fed the direct SDI route from the live HDMI program instead of the unlocked
SDI loop. Fresh readback showed both HX inputs and both LX inputs locked at
1080i59.94, with both devices online and no errors. The TBS Overlay preview
showed the program through the direct SDI route; its scaler-targeted UMD was
absent, as expected. The original HX SDI OUT `SDI IN`, HX HDMI OUT `Scaler /
TPG`, and LX `HDMI to HDMI and SDI` settings were restored and read back. The
preview again showed the program with the UMD, and the temporary button was
cleared.

On 2026-11-17, with that crossed-SDI patch restored (HX SDI OUT `SDI IN`, LX
`HDMI to HDMI and SDI`), routing HX HDMI OUT to `SDI IN` showed `NO SIGNAL` in
the TBS preview, although the preceding HX status read showed SDI locked at
1080i59.94. Restoring HX HDMI OUT to `Scaler/TPG` brought back the program and
UMD. A fresh 77-step export matched the saved pre-test profile exactly. This
result applies to the crossed-SDI routing combination; the separate direct-SDI
test above passed after changing HX SDI OUT and LX mode to break that return
path.

On 2026-11-18, a second temporary Companion button routed HX SDI OUT from
`Scaler / TPG`, set the LX to `SDI to HDMI and SDI`, and routed HX HDMI OUT
from `SDI IN`. The TBS Overlay preview showed the live program and HX UMD
through the scaler → SDI → LX → HX SDI input → HDMI path. Fresh readback
confirmed all four inputs locked at 1080i59.94, both converters online, and no
device errors. The original HX SDI OUT `SDI IN`, HX HDMI OUT `Scaler / TPG`,
and LX `HDMI to HDMI and SDI` settings were restored. The restored readback
showed HX SDI and HDMI locked, LX HDMI locked, and LX SDI unlocked; the
preview showed the program and UMD. The temporary button was cleared.

### Centre-cross graticule

On 2026-11-17, a temporary Companion action enabled the HX Centre Cross
graticule with its existing colour code 16. The TBS encoder's Overlay-page
preview showed the centre marker over the live program picture and UMD. Fresh
service readback confirmed Centre Cross On. The same action restored it Off;
final readback confirmed Centre Cross Off, UMD On, TPG Off, and both converters
online without discovery errors. The temporary Companion button was cleared.

### Safe Title graticule

On 2026-11-17, a temporary Companion action enabled Safe Title with its
existing colour code 16 and horizontal/vertical margins at 10% and 90%. The
TBS Overlay-page preview showed a faint rectangle over the live program
picture and UMD. Fresh service readback confirmed Safe Title On. The same
action restored it Off; final readback and a refreshed preview showed the
boundary removed, with the original colour and geometry, UMD On, and TPG Off.
Both converters stayed online without discovery errors, and the temporary
button was cleared.

### Input-format status banner

On 2026-11-17, a temporary Companion action set the HX input-format banner to
**Show Always** (code 2). The TBS encoder's Overlay-page preview showed the
banner over the live HDMI program picture while the HX UMD remained visible.
The action was returned to its original **Show for 20 seconds** setting
(code 1); a fresh Pi service readback confirmed code 1, HX online, UMD enabled,
and TPG Off. The temporary Companion button was cleared, leaving its slot
empty. This verifies visible output for the persistent banner setting and
restores the baseline. Reapplying code 1 while the HDMI input remained locked
at the same format did not immediately show the banner; the trigger and
20-second timeout behavior remain unverified and may require an input-format
change.

A separate web-panel check on 2026-11-17 also set **Show Always** (code 2),
which visibly displayed the input-format banner over the TBS program preview.
The setting was restored to **Show for 20 seconds** (code 1); after 22 seconds,
the banner was absent. A fresh profile export matched the saved pre-test HX
profile across all 77 steps. This independently verifies the web write path,
visible persistent mode, and exact restoration; the 20-second trigger itself
still needs a real input-format transition to measure.

## Companion parity

All 54 individual device control routes are referenced in both the web and
Companion source, with no missing or extra paths. This comparison checks route
coverage. Live action checks are recorded below. `/api/status` is read-only.

At 9:28 PM CST on 2026-11-17, the Companion Connections page showed both
configured `decimator-net` connections enabled on version 0.1.48. The HX and
LX variable pages each reported `online=yes`; a contemporaneous Pi status
read showed both serials online with no discovery error. This confirms current
Tailnet service-to-Companion status delivery, not every action's behavior.

At 11:25 PM CST, the Pi web panel at `192.0.2.10:8765` reported two
available devices. Companion 5.1.3 showed both configured `decimator-net`
connections enabled and OK on version 0.1.49. Their variables reported both
devices online; the LX HDMI and SDI inputs were locked at
`HD 1920x1080i59.94`. The HX and LX variable pages showed no discovery, device,
or service polling errors. This confirms the current Tailnet browser and
Companion polling path; it does not cover every action or low-memory stress on
the 1 GB baseline.

Both local Companion connections showed healthy status after switching to
the installed decimator-net 0.1.44 package. The packaged MD-LX connection
reported `HDMI to HDMI and SDI`. The 0.1.44 build's Companion OUT IMAGE
ASPECT action displays Fit (Letter/Pillar Box or Anamorphic) for code 0,
matching the web panel.

On 2026-11-16, both configured Companion connections (`MD-HX` and `MD-LX`)
showed green/OK status while the service reported both converters online. The
Companion variable pages reported `online=yes` for both connections. The HX
page also showed serial `CLD001`, firmware 2.0, HDMI input locked, and the
same four aspect raw codes (`0, 0, 0, 31`) as the service snapshot. This
verifies live status delivery and connection health; it does not validate all
Companion write actions.

After correcting the UMD foreground raw-code order and restarting the service,
the HX Companion variables page showed foreground code `22` as `Yellow
(Transparent 0%)`, matching the capture output. The service also read back the
original UMD foreground code 22, TPG disabled, and test-pattern code 0. The
focused `decimctl` write tests passed (27 tests); this checks register-write
helpers and label returns, not every palette entry on hardware.

On 2026-11-16, a temporary Companion button ran the module's **Set HX UMD
foreground colour** action against the live HX. Selecting `None` set the
foreground to code 24; QuickTime showed the text in near-black, matching the
web-panel test. Running the same action with `Yellow (Transparent 0%)`
restored code 22 and the yellow capture overlay. Companion's HX variables
returned `Yellow (Transparent 0%)` and raw code `22`; the temporary button was
cleared after the check. This verifies the Companion action → service → HX
write/readback → capture path for this control.

In a separate Companion check, a temporary button ran **Set HX test pattern
generator** with Enabled set to On. QuickTime's Blackmagic capture showed the
HX's SMPTE HD bars with the UMD overlay. The action was run again with Enabled
set to Off; the Mac desktop returned on the capture with the overlay still
visible. The service's test-pattern readback remained set to SMPTE HD Bars
while disabled. The temporary Companion button was cleared after the check.
This verifies the Companion action → service → HX → capture path for TPG
enable and disable; no audio test was performed.

Another temporary Companion button ran **Set HX UMD overlay** with Enabled
set to Off. The capture still showed the Mac picture but no UMD text. Running
the same action with Enabled set to On restored the original text overlay.
The temporary button was cleared. This verifies the Companion UMD visibility
action in both states through the capture output.

On 2026-11-17, the same temporary Companion action was verified again over
Tailnet using the TBS encoder's overlay-page preview. Turning UMD Off removed
the text from the preview while the program picture stayed present; turning it
On restored the same text. Fresh Pi service readback confirmed both states,
and the original enabled setting was restored before the temporary button was
cleared.

In a follow-up, a temporary **Set HX scaler output format** Companion action
was configured for `HD 1920x1080i50` and triggered. The web panel read back
`HD 1920x1080i50`, and QuickTime showed the Mac picture with its UMD overlay.
The same Companion action was restored to `HD 1920x1080i59.94` and triggered;
the panel read back that value and the Mac picture remained visible. This
confirms the Companion write and capture path for both modes on this chain.
The earlier black preview was transient; this follow-up did not show a black
interval. The temporary button was cleared.

On 2026-11-16, a temporary Companion button ran **Set HX UMD background
colour** with `Red (Transparent 0%)`. The Blackmagic capture showed the text
over a solid red band. The same action restored `Black (Transparent 50%)`; the
web panel read back that label and the capture returned to the original
semi-transparent black band behind the yellow text. The temporary button was
cleared. This verifies the Companion action → service → HX → capture path for
one UMD background colour and confirms restoration of the starting value.

On 2026-11-18, a temporary Companion button set the HX UMD background to
`None` (code `0`) while the foreground stayed Yellow (Transparent 0%). The
web-panel readback showed background code `0`, and the TBS overlay preview
showed the text without its backing strip. Running the same Companion action
with `Black (Transparent 50%)` restored code `1`; fresh panel readback and the
TBS preview confirmed the original backing. The temporary Companion button
was cleared and verified empty.

On 2026-11-16, a temporary Companion button applied a one-step JSON profile to
reassert the live HX UMD foreground code `22`. The module reported
`Applied 1 profile step(s) to CLD001` with no error, and its variables showed
`Yellow (Transparent 0%)` / code `22` afterward. The temporary button was
cleared after the check. This verifies the Companion profile action → service
→ HX write/readback path for a live profile step.

A separate Companion profile check reasserted MD-LX `LXA001`'s current
`HDMI to HDMI and SDI` output mode (code 3). The module reported
`Applied 1 profile step(s) to LXA001` after the service's output-mode
setter verified the write. The temporary button in slot `1/1/2` was cleared.

On 2026-11-16, the live service exported the current settings of HX
`CLD001`, reapplied all 77 steps, then exported again. The apply request
reported success for every step, and the final step list matched the
baseline exactly. This checks full profile replay through the service with
the current settings. The recorded post-reset profile has different routing
and was not applied in this check.

On 2026-11-17, an SSH client exported the current 77-step HX profile from the
Pi-hosted service and posted that same profile back to `CLD001`. The Pi log
records HTTP 200 for `/api/profile/apply`, followed by `BrokenPipeError` while
writing the response: the SSH wrapper's 60-second response timeout had closed
the connection. The service returns HTTP 200 only after every profile setter
succeeds, so this server-side result indicates that all 77 write/readback
steps completed. The wrapper did not receive the result body or run its
post-apply export comparison. A later status poll still showed both devices
online with no discovery error, and a fresh HX export still contained 77
mapped steps with no warnings. This is Pi-side apply evidence, but not a
byte-for-byte before/after profile comparison.

On 2026-11-17, the service exported 77 HX profile steps and one LX output-mode
step through the read-only profile endpoint; neither export returned warnings.
The web Setup page's **Export profile JSON** button populated its editor with
the same 77 mapped HX settings and showed **Exported 77 mapped settings**.
The Companion 0.1.45 package, which adds a profile-export action and custom
name variable, built successfully and is installed in Companion's module
directory. At that point the two configured connections still reported
runtime version 0.1.44. A local runtime harness invoked the built 0.1.45 export
action against the live service for both serials: HX exported 77 steps and LX
exported one step, with empty errors and the expected custom-name values. This
checks the module action and service response, not the live Companion UI
integration for 0.1.45.

On 2026-11-17, a temporary Companion 0.1.45 MD-HX connection was configured
for `CLD001`. A temporary button ran **Export current configuration profile
(JSON)**. Companion's `profile_export_result` variable reported
`Exported 77 profile step(s) from CLD001`, `profile_export_error` was empty,
and `profile_export_json` contained the JSON profile. This verifies the live
Companion UI action → 0.1.45 module → read-only service export path. The action
did not write converter settings. The temporary button and connection were
removed afterward.

Later on 2026-11-17, the two original enabled Companion connections were
upgraded in place to 0.1.45: MD-HX `CLD001` and MD-LX `LXA001`. Companion
showed both connections in OK state at that version. Their labels, service
URL, serial assignments, and 2000 ms poll intervals remained intact. At
17:29 UTC, a fresh service status response reported both converters online
with no discovery error. HX HDMI was locked at `3G-A 1920x1080p60`; LX HDMI
was locked at `HD 1920x1080i59.94`; both SDI inputs were unlocked. The HX test
generator and test-audio outputs were Off, and the LX output mode remained
`HDMI to HDMI and SDI`. No converter settings were changed during this
connection-version check. A separate 30-second read-only poll then returned
16 successful status responses; both serials were online in every response,
with no HTTP or USB discovery errors. Companion's 0.1.45 variable pages also
listed the new `custom_name` variable for both configured device connections.

With those original connections on 0.1.45, a temporary Companion button ran
the export action first against MD-HX, then against MD-LX. Their result
variables reported 77 steps for `CLD001` and one step for `LXA001`; both
error variables were empty and each JSON output named the expected device
model and serial. The button slot was cleared afterward. This confirms the
export action and output variables on both actual configured connections;
converter settings were not changed.

On 2026-11-17, Auto Save Off/On, all eight LCD Off Time choices, and all eight
Back to Status choices passed live readback and were restored. The service's
human-readable LCD labels are the device enum names (`T_5s` through `NEVER`);
the choices correspond to 5 seconds through 30 minutes and Never. The final
settings matched the starting profile.

On 2026-11-17, with the MD-HX and MD-LX Companion 0.1.45 connections using the
Pi-hosted service, a temporary button ran **Set LX output mode** on
`LXA001`. Auto Select (code 0) was applied; the Pi service logged HTTP 200
and a fresh profile export read code 0 while the LX HDMI input remained locked
at `HD 1920x1080i59.94`. The same action restored `HDMI to HDMI and SDI`
(code 3); the Pi logged a second HTTP 200, and fresh export verified code 3,
with the LX online and the HDMI input still locked. The temporary button in
slot `1/0/1` was cleared. This verifies the Companion action → Pi service → LX
write/readback path for both the alternate and restored output modes; the
capture image was not observed during this check.

On 2026-11-17, after the HX and LX USB interfaces were reset individually on
the Pi, the configured Companion MD-HX and MD-LX variable pages each reported
`online=yes`. The temporary Companion variable filter was cleared afterward.
This confirms both connections resumed status reporting after the USB resets;
physical unplug/replug recovery remains unverified.

## Hardware availability

The Blackmagic capture showed HX Group 1 as vertical bars at the left for
style 0, and horizontal bars at the top for style 1. Group 1 was enabled,
combination was Bar and Float, and HDMI test audio was set to 1 kHz during
the check. Both captures showed the scale without visibly active bars.
The original meter and tone settings were restored and the full exported
profile matched the starting configuration.

Live HX readback confirmed both threshold limits (−100 and 0 dBFS),
one half step (−99.5 dBFS) for each threshold, bar thickness at 2 and 24,
and margin at 0%, 0.5%, and 25%. After restoration the full profile
matched the starting configuration. This checks stored values; threshold
response against a calibrated input remains unverified.

On 2026-11-17, all 35 audio-meter choices passed live service write/readback
on HX `CLD001`: each of the four group enables (0/1), style (0–1),
combination (0–3), transparency (1–3), scale enable (0/1), bar scale (0–6),
bar ballistics (0–2), float ballistics (0–2), and reference level (0–2).
Every choice read back as requested. The service restored the captured values
after each field and again in a final restore pass; the final values matched
the starting state: all groups disabled, Vertical Bars, Bar and Float,
transparency 0%, scale enabled, AES/EBU, bar VU, float IEC2, and −20 dBFS.
This sweep verifies saved settings, not visible behavior for every combination
or metering response to a calibrated signal.

A separate one-field-at-a-time audit recorded the raw bytes `0x60..0x66` before
and after 16 live writes, including every group enable and each menu/threshold
field. Each write changed only its expected byte; a fresh read returned the
requested value, and the immediate restore returned the entire seven-byte
range to `00 f8 40 0a 02 14 28`. The detailed snapshots are in
[`hx-audio-meter-register-mapping-2026-11-17.json`](evidence/hx-audio-meter-register-mapping-2026-11-17.json).
These offsets and masks are now documented from direct device observations;
no UCP application internals were used.

On 2026-11-17, all 25 choices in each Safe Action, Safe Title, Centre Cross,
and Outside SA Color menu passed live write/readback and were restored. A
front-panel step from Blue (Transparent 25%) to Green (Transparent 25%) changed
byte `0x5b` from `0x11` to `0x12`, confirming the color menu code is split over
the low five bits: None is raw 0, while menu choices 1–24 use raw values 8–31.
`decimctl` and the service now translate between menu index and stored code;
the field was restored to None and raw byte `0x00`.

All 25 UMD foreground, UMD background, input-format foreground, and
input-format background options passed live readback; all eight No Signal
foreground and background colors and all three input-format banner modes also
passed. The 119 successful writes were restored to the captured baseline.

Audio from the Blackmagic return was measured with the HX HDMI test tone
off, on at 1 kHz, then off again. The 1 kHz component did not rise reliably
when the tone was enabled; it was stronger in the final off sample. The
capture mix therefore does not verify tone delivery or meter response.
The starting tone setting was restored and the exported profile matched.

After macOS was switched to HDMI audio, a separate source-tone check
showed the Group 1 scale with no visible active bars. The 440 Hz component
of the Blackmagic return measured about −66 dBFS before playback and
−69 dBFS during playback. The return did not verify that the source tone
reached the HX or the ATEM mix. The meter settings were restored.

With ATEM input 4 (CAM2) disabled in the program mix, its own stereo
meters were dark during the Mac source-tone check. In a separate A/B
check, the HX's built-in 1 kHz HDMI tone raised both input 4 bars to
roughly −20 dB, and the bars fell when the HX tone was turned off.
This verifies HX test audio through the LX to the ATEM input. The ATEM
mix was untouched and the original HX profile matched after restoration.

The split HDMI test tone (code 3) also raised both ATEM input 4 bars.
Six snapshots during playback showed both channels at similar levels.
These snapshots verify signal on both channels, but do not resolve the
interruption cadence of the right channel described in the manual.
The HDMI test tone was restored to Off and the original profile matched.

On 2026-11-17, all four documented test-audio choices passed fresh live
readback on both HX outputs (eight checks total): Off, 1 kHz, the 1 kHz / 500 Hz
broken-tone sequence, and left 1 kHz / right broken 1 kHz. HDMI and SDI test
audio were each restored to Off. The first two tone modes had previously been
checked at the ATEM input; the other signal patterns were not audio-monitored
during this register sweep.

On 2026-11-17, live readback passed for all 41 scaler output formats, three
SDI output sources, three HDMI output sources, two scaler sources, four scaler
references, four overlay targets, seven HDMI output types, both 3G-B levels,
both Output 1 loop states, both 1080i-as-PSF states, and both values for each
image flip. The initial setting for every control was restored and verified.
The converter inputs remained HDMI `HD 1280x720p50` and SDI `Unlocked` on the
HX; after restoration the LX HDMI input was locked at `HD 1920x1080i59.94` and
the LX SDI input was `Unlocked`, matching the HX's restored SDI-input route.
This records register behavior; each resulting video mode was not visually
checked on the capture card.

On 2026-11-17, all nine documented audio-pair source values (Groups 1–4,
Pairs 1–2, and Off) passed live write/readback on each of the four HDMI and
eight SDI output pairs. This covered 108 assignments. The original HDMI and
SDI pair maps were restored and matched the starting state. This verifies
selection storage and byte preservation; audio content from each source was
not monitored during the sweep.

On 2026-11-17, all 58 MD-HX test-pattern selections passed live write/readback
while the generator was Off. The pattern code returned to its initial value,
and a final read confirmed the generator remained Off. Black and Red 100% had
previously been confirmed visually on the capture card; the remaining pattern
outputs have not been visually checked.

On 2026-11-17, all five MD-HX horizontal-filter settings (`auto`, `none`,
`low`, `medium`, `high`) passed live service write/readback. Motion-detect
levels 0, 1, 31, 32, 33, 511, 512, 1022, and 1023 also read back exactly.
The original `auto` filter and level 32 were restored and verified. These
checks verify stored values; filter quality and motion detection behavior
still need comparison using moving video.

macOS reported HDMI Audio as its default playback device during
diagnosis. With the test generator off, the next comparison is the same
Mac tone on the HX's direct HDMI IN route and on its Scaler route.
Compare ATEM input 4 at each stage before using the overlay to judge
meter response. This comparison needs a window when changing the video
route is safe.

The route comparison then ran on the separate converter test chain.
With the HX tone off, a 440 Hz Mac tone did not move the ATEM input 4
stereo bars on either the HX Scaler or direct HDMI IN route. The reported
peak stayed at −19.02 dB. Switching around the scaler did not recover
source audio in this setup. The original route and full HX profile
were restored and verified.

After launching the web service with USB access, both converters enumerate
and poll successfully: HX `CLD001` reports HDMI `3G-A 1920x1080p60` and SDI
`Unlocked`; LX `LXA001` reports SDI and HDMI `HD 1920x1080i59.94`. A
sandboxed scan returned an empty list while macOS IORegistry still showed both
serials. The same `decimctl.list_devices()` call outside the sandbox returned
both devices. Companion's module worker processes had no USB handles; the
service was the only process that needed device access.

On 2026-11-14, the user disconnected HDMI/capture hardware and both converters'
USB connections. The live web panel continued listing HX `CLD001` and LX
`LXA001`, marked both Offline, showed `0 of 2 devices online`, and reported
`USB device not found` for the selected HX. Its prior last-seen time remained
visible. This confirms offline retention and reporting during simultaneous USB
removal; reconnect recovery is still pending.

On 2026-11-17, each converter's USB interface was reset individually on the
Pi 4B with `usbreset` (LX, then HX). Each reset completed successfully. After
the HX reset, 12 consecutive one-second API samples reported both serials
online with no discovery or device errors. This confirms service recovery
after a USB device reset; a physical unplug/replug cycle remains untested.

On 2026-11-16, the service discovered both converters over USB and read their
status without a discovery error. Ten status polls spaced two seconds apart
reported both devices online each time. The HX (`CLD001`, firmware 2.0)
reported SDI Unlocked and HDMI `HD 1280x720p50`; its configured routes were
SDI output from SDI IN, HDMI output from the scaler, HDMI IN as the scaler
source, Source reference, and Scaler/TPG as the overlay target. Its scaler
format was `HD 1920x1080i59.94`. The LX (`LXA001`, firmware 1.1) reported
SDI Unlocked and HDMI `HD 1920x1080i59.94`, with output mode `HDMI to HDMI and
SDI`. This verifies current two-device discovery and status decoding, and a
short period of stable polling. It does not verify recovery across a live USB
unplug/replug or a sustained run; those checks remain open.

At 21:12 UTC the same day, a further read-only API poll again reported both
converters online: HX `CLD001` with HDMI locked at `HD 1280x720p50`, and LX
`LXA001` with HDMI locked at `HD 1920x1080i59.94`. No settings were changed
during this check.

Later that day, after the user added the capture source, QuickTime listed
**Blackmagic Design** as a camera and microphone. Selecting its camera input
showed the Mac desktop with the HX's yellow UMD overlay. The closing quote and
the `5DESIGN` suffix after the previously terminating NUL were visible,
confirming that subsequent bytes in the stored 16-byte text field are rendered.
This initial check confirmed the current string and output path; the later
printable-ASCII sweep is recorded in the UMD character observation section.
No recording was started and no converter setting was changed. A service
status snapshot at 21:20 UTC still reported both HX `CLD001` and LX `LXA001`
online, with the HX HDMI input locked at `HD 1280x720p50` and the LX HDMI input
locked at `HD 1920x1080i59.94`.

At 5:56 PM local time, after the native UCP app was closed, the refreshed web
panel successfully read both converters. HX `CLD001` reported firmware 2.0,
SDI Unlocked, and HDMI `HD 1280x720p50`; LX `LXA001` reported firmware 1.1,
SDI Unlocked, and HDMI `HD 1920x1080i59.94`. QuickTime still showed the Mac
picture and yellow UMD overlay at 5:57 PM. The service had briefly reported
only one of two devices online during the foreground-colour check before UCP
was closed; this recovery is consistent with USB ownership contention but
does not establish the cause of the earlier intermittent count.

A fresh read-only poll at 21:26 UTC again found both converters online. The HX
HDMI input remained locked at `HD 1280x720p50`; the LX HDMI input remained
locked at `HD 1920x1080i59.94`. Both SDI inputs reported `Unlocked` in this
snapshot. No converter settings changed during the poll.

At 21:59 UTC, the local service still reported both converters online, but its
configuration response did not include the new background menu-index fields.
The source changes therefore still need a service restart before the revised
mapping is active in the live web panel. No converter settings were changed.

During a visible UCP 3.0.6 inspection on 2026-11-16, its header first showed
`Available Devices = 2` with MD-LX `LXA001` selected. In later read-only UI
observations the count fell to `1`; MD-LX still showed HDMI locked at
`HD 1920x1080i59.94` and SDI Unlocked. The decimator-net API was not responding
to a shell request from the managed command environment during the inspection.
A later host-level check found the Python service listening on
`127.0.0.1:8765`, and Safari loaded the panel with two available devices. The
shell restriction therefore does not establish that the service had stopped
during the UCP count fluctuation, and this observation does not isolate the
cause. No UCP controls that write device settings were activated.

In a later live panel check on 2026-11-16, Safari loaded the web service and
reported two discovered devices but only one online. HX `CLD001` was offline
with `unable to claim usb device` / `Could not claim the FTDI USB device`, last
seen at 5:39:34 PM. The UCP app was also running according to the host app
inventory. Concurrent USB ownership is the leading explanation for this
specific failure; a macOS FTDI driver could also prevent the claim. This was
not an HTTP service outage, and no device settings were changed.

Just after 6:00 PM local time on 2026-11-16, the service had no listener on
`127.0.0.1:8765`, and a request to `/api/status` could not connect. The native
UCP app was closed. Starting the existing `decimator-web` entry point restored
the listener and status API; a fresh snapshot reported both converters online
with no discovery error. HX `CLD001` reported HDMI `HD 1280x720p50` and SDI
Unlocked; LX `LXA001` reported HDMI `HD 1920x1080i59.94` and SDI Unlocked.
This establishes that the web service process was stopped before restart; it
does not establish why it stopped.

## Load Defaults observation

On 2026-11-14, with the web service stopped to avoid USB contention, UCP 3.0.6
ARM selected HX `CLD001` and invoked its visible **Load Defaults** button.
Before the reset, the test changed audio-meter style, combination,
transparency, bar ballistics, and the stored UMD text. After the reset, visible
UCP pages showed the tested values back at Vertical Bars, Bar and Float, 0%
transparency, VU bar ballistics, and `DECIMATOR DESIGN`. Meter groups remained
off. The Control page showed SDI IN for both output sources, SDI IN as the
scaler source with Source reference, and SDI IN as overlay target.

After closing UCP, a host-level read found both converters online. Comparing
the HX's 208-byte raw register snapshot with the pre-test baseline showed four
changed bytes, at offsets `0x31` through `0x34`. The baseline had both outputs
and overlay target routed to Scaler, with HDMI IN as scaler source; the
post-reset values matched the visible SDI-input defaults. The meter and UMD
values already matched their post-reset values in the pre-test baseline, so
their reset writes cannot be isolated by this before/after byte diff. The full
snapshots and decoded settings are preserved in
[`docs/evidence/hx-load-defaults-2026-11-14.json`](evidence/hx-load-defaults-2026-11-14.json).

This experiment maps observable reset effects, not the reset command. No UCP
application internals or USB traffic were inspected. Keep the factory-reset
action unavailable until its trigger has a public/authorized implementation
path. A configuration file can later apply individually mapped settings, but
that is distinct from the device's factory Load Defaults operation.

On 2026-11-17, the web Setup page's built-in **Observed MD-HX defaults**
profile was applied to HX `CLD001`. The service reported all 77 profile
steps applied. A fresh export matched the bundled 77-step profile exactly,
with zero differing steps. The saved pre-test profile was then applied; the
service again reported all 77 steps applied, and a fresh export matched the
saved profile exactly, also with zero differing steps. The TBS Overlay preview
showed the program picture and HX UMD afterward, while TBS Effect #0 remained
Off. This verifies mapped profile replay and rollback against live readback; it
does not invoke or replace the native UCP reset. The restored UMD text is the
pre-existing unusual test string, which appears garbled in the preview.

Before the first front-panel Aspect test, the HX snapshot was
`sdi_to_sdi=0`, `sdi_to_hdmi=0`, `hdmi_to_sdi=0`, and `hdmi_to_hdmi=31`. The
final byte was previously shown as `255`; masking its reserved upper three
bits according to the upstream `decimctl` register comment produces the
5-bit value `31`.

## Public references

- Manufacturer MD-HX Hardware Manual FV2.0 — MD-HX V2 operating manual,
  including Aspect (p. 10), Graticules (pp. 14–16), Text Overlays (pp. 17–18),
  and Setup (p. 19).
- Manufacturer MD-LX brochure — MD-LX supported conversion modes and
  product specifications. The official MD-LX product page currently links the
  brochure and control-panel download, rather than a separate operating manual.

## Aspect mapping by front-panel observation

All four V2 aspect menus are now mapped to raw register fields:

1. Open the web panel's Aspect page and record its four raw codes. The status
   API also carries the current `raw_registers_hex` snapshot for byte-level
   comparisons when a menu change does not affect a named field.
2. Use the MD-HX front panel to advance exactly one value in one Aspect menu
   listed on manual page 10.
3. Wait for the status poll and record which route-specific code or raw byte
   changes.
4. Record which raw code or raw byte changes and restore the original
   front-panel value.
5. Add the corresponding masked web and Companion writes after the bit field is
   identified and verify with fresh readback.

### Observed mapping

A live MD-HX V2 service sweep wrote and read back all six OUT IMAGE ASPECT
codes, 0–5. IN IMAGE ASPECT remained at code 0 on every read. The original
OUT IMAGE ASPECT code 0 was restored and verified. This checks register
readback and isolation of the two fields. Visual framing and UCP labels
were outside this check.

A second sweep wrote and read back all 28 IN IMAGE ASPECT choices (codes
0–27). OUT IMAGE ASPECT stayed at code 0 throughout. The original IN IMAGE
ASPECT code 0 was restored and verified.

After clearing the stale VLC capture caller described above, a controlled visual
check used the current program frame through the TBS encoder. With IN IMAGE
ASPECT code 1 (`4:3 (1.333)`) and OUT IMAGE ASPECT code 0, the capture showed a
centered 4:3 picture with pillar bars. Setting OUT IMAGE ASPECT to code 1
(`AN or CC`) while IN IMAGE remained at code 1 filled the 16:9 frame and
enlarged the picture, visibly confirming the center-cut behavior. A separate
OUT code 0→1 change with IN IMAGE at code 0 and a 16:9 source showed no
discernible frame change. Both image-aspect codes were restored to 0 and
confirmed by fresh status readback; HX HDMI and SDI remained locked at
`HD 1920x1080i59.94`. The reader was stopped after capture, and no encoder
settings changed.

On 2026-11-17, temporary Companion actions repeated the comparison over the
TBS overlay-page preview. While IN IMAGE stayed at 4:3, OUT codes 2 (`AN or LC
or TC`) and 3 (`AN or RC or BC`) filled the frame with progressively larger
crops; code 3 clipped the top of the source image. Codes 4 (`16:9`) and 5
(`Stretch`) both filled the frame and appeared alike on this source. Code 0
restored the centered 4:3 picture with pillar bars. Fresh Pi readback matched
each selection. Both aspect fields were restored to code 0, verified, and the
temporary Companion button was cleared. This confirms code writes and visible
framing for this 4:3 setting; a different source is still needed to distinguish
the 16:9 and Stretch behavior.

Both SD aspect selectors accepted and retained 4:3, 14:9, and 16:9
(codes 0–2). Each write preserved the other three aspect fields. Both SD
selectors were restored to 4:3. This was a register check with an HD
input and output, so SD framing remains unverified.

The web preview uses the SD menu ratios for interlaced SD modes, as
described by the firmware 2.0 manual. In Safari, simulated 480i input and
576i output status produced the expected frame proportions for 4:3,
14:9, and 16:9 in both directions. This verifies the diagram's frame
proportions. The hardware's SD framing still needs a capture check.

With an HDMI desktop source and the scaler output at 1080i59.94, a
Blackmagic capture sweep used a forced 4:3 input image and all six OUT
IMAGE ASPECT choices. Fit produced centered pillar bars; the center,
start, and end crop choices visibly moved the crop vertically. The 16:9
choice filled the frame. In the central 480×200 region of the downscaled
captures, Stretch was nearly identical to the top-aligned crop (SSIM
0.9964 versus 0.1702–0.3918 for the other four choices). The manual
lists Stretch without defining its geometry. This observation applies
to the tested 4:3 override and 16:9 output. Both original image aspect
codes were restored and read back.

Repeating the sweep with the 72:35 (2.057:1) input override at the same
1080i59.94 output also matched the start-aligned crop (left cut in this
case, SSIM 0.9966 versus 0.4264–0.4970 for the other modes). Both original
aspect codes were restored. The web preview uses the observed start
alignment for Stretch in 16:9 output frames.

- Advancing SD IN ASPECT once changed only `sdi_to_sdi` from `0` to `1`;
  `sdi_to_hdmi`, `hdmi_to_sdi`, and `hdmi_to_hdmi` stayed `0`, `0`, and `31`.
  This maps SD IN ASPECT to `DUC_S2S_Aspect` for this test. The manual lists
  the choices in order as 4:3, 14:9, 16:9. The service then wrote 14:9 and
  read back code `1`, and restored the original 4:3 with readback code `0`.
  The other three aspect bytes stayed unchanged throughout.
- Advancing SD OUT ASPECT from 4:3 to 14:9 changed only `sdi_to_hdmi` from `0`
  to `1`; `sdi_to_sdi` stayed at `0`. The manual lists 4:3, 14:9, and 16:9 in
  that order. This maps SD OUT ASPECT to `DUC_S2H_Aspect`. The service wrote
  code `0` and read it back; the four codes returned to `0`, `0`, `0`, and `31`.
- Advancing IN IMAGE ASPECT from `Input` to `4:3 (1.333)` changed only
  `hdmi_to_sdi` from `0` to `1`; SD IN stayed at `0`. This maps IN IMAGE
  ASPECT to `DUC_H2S_Aspect`. The manual lists 28 choices in menu order. The
  service setter uses that list. It restored code `0` (`Input`) with fresh
  readback; SD IN, SD OUT, and HDMI to HDMI codes remained `0`, `0`, and `31`.
- Advancing OUT IMAGE ASPECT from `AN or LB or PB` to `AN or CC` changed raw
  byte `0x25` from `0x00` to `0x20`; the low five IN IMAGE bits stayed `0` and
  the four low-five-bit aspect codes were unchanged. Returning to the first
  choice restored byte `0x25` to `0x00`. OUT IMAGE occupies the upper three
  bits of `DUC_H2S_Aspect`; its six documented values follow menu order. The
  new service setter then wrote code `1` and verified `0x20` while preserving
  IN IMAGE code `0`, then restored code `0` and verified `0x00`.

### Graticule mapping

The manual lists three action selections (Anamorphic, 16:9 LB on 4:3, and
4:3 PB on 16:9) and eight geometry values: SA Horz Start/End, SA Vert Start/End,
and ST Horz Start/End, ST Vert Start/End. All eight geometry fields have been
changed in isolated front-panel observations and their original values were
restored through the web service. Anamorphic was tested from both alternate
presets and restored all eight bounds to the observed defaults.

- An initial Anamorphic selection on the already-default geometry changed no
  bytes. In a controlled follow-up, the user selected it after 4:3 PB on 16:9;
  the four altered vertical bounds returned to default. After selecting
  Anamorphic following 16:9 LB on 4:3, the four altered horizontal bounds also
  returned to default. The final defaults are SA 5/95% and ST 10/90%. Bytes
  `0x24..0x26`, colors, and enable bits did not change. Safe Action was returned
  Off and all original bounds were verified.
- Pressing ENTER on 16:9 LB on 4:3 with Safe Action enabled changed four
  horizontal bounds: byte `0x51` (`5.0%` → `17.5%`), `0x53` (`95.0%` → `82.5%`),
  `0x56` (`10.0%` → `22.5%`), and `0x58` (`90.0%` → `77.5%`). Vertical bounds,
  aspect bytes, and colors did not change. The user saw a visible change. The
  service restored all four original horizontal values and Safe Action Off,
  with fresh readback. The new `decimctl` method and service endpoint then
  applied those same four values, verified them against fresh hardware reads,
  and restored the original geometry again.

- Pressing ENTER on 4:3 PB on 16:9 with Safe Action enabled changed four
  vertical bounds: byte `0x52` (SA Vert Start, `5.0%` → `17.5%`), `0x54`
  (SA Vert End, `95.0%` → `82.5%`), `0x57` (ST Vert Start, `10.0%` → `22.5%`),
  and `0x59` (ST Vert End, `90.0%` → `77.5%`). Horizontal bounds, colors, and
  aspect bytes did not change. After capturing the preset, the web service
  restored all four original vertical values and Safe Action Off, with fresh
  readback. The mapped `decimctl` setter, service endpoint, web button, and
  Companion action apply these four values and verify them after writing.

- Turning Graticules → Safe Action from Off to On changed only bit 0 at byte
  `0x50`, from `0x2e` to `0x2f`. The setter masks that bit and preserves the
  remaining byte. The manual lists Off/On. The service wrote Off and verified
  the original `0x2e` value.
- Turning Graticules → Safe Title from Off to On changed only bit 0 at byte
  `0x55`, from `0x2e` to `0x2f`; neighboring graticule bytes and the Safe
  Action byte were unchanged. A transient change at input-status byte `0x11`
  returned to baseline on the next poll. The masked Safe Title setter writes
  Off and verifies the original `0x2e` value.
- Turning Graticules → Centre Cross from Off to On changed only bit 0 at byte
  `0x5a`, from `0x2e` to `0x2f`; the Safe Action and Safe Title bytes remained
  `0x2e`. A transient input-status change at byte `0x11` returned to baseline.
  The masked Centre Cross setter writes Off and verifies the original `0x2e`.
- Advancing Graticules → SA Color from White (Transparent 25%) to Black
  (Transparent 0%) changed byte `0x50` from `0x2e` to `0x30`; Safe Action's
  enable bit 0 remained Off. Bits 1–5 advanced from encoded code 23 to 24,
  matching menu indices 16→17 with an observed code base of 7. The service
  restores menu index 16 and verifies the code.
- Advancing Graticules → ST Color from White (Transparent 25%) to Black
  (Transparent 0%) changed byte `0x55` from `0x2e` to `0x30`. Safe Title's
  enable bit 0 stayed Off. Bits 1–5 advanced from code 23 to 24, using the same
  menu code base 7 as SA Color; the service restores menu index 16 and verifies.
- Advancing Graticules → CC Color from White (Transparent 25%) to Black
  (Transparent 0%) changed byte `0x5a` from `0x2e` to `0x30`. Centre Cross's
  enable bit 0 stayed Off. This matches the same bits 1–5 code transition,
  23→24; the service restores menu index 16 and verifies.
- Advancing Graticules → Outside SA Color from None to Black (Transparent
  50%) changed byte `0x5b` from `0x00` to `0x08`. The menu mapping stores None
  as raw 0 and subsequent menu values as raw 8–31 in bits 0–4. The setter
  preserves bits 5–7 and restores None.
- Advancing Graticules → SA Vert Start once changed byte `0x52` from `0x0a` to
  `0x0b`, matching 5.0% → 5.5%. This establishes 0.5% units for this field.
  The web and Companion setters accept 0–100% in 0.5% steps. The service
  restored 5.0% and verified fresh readback `0x0a`.
- Advancing Graticules → SA Horz Start once changed byte `0x51` from `0x0a` to
  `0x0b`, matching 5.0% → 5.5%. The web and Companion setters accept 0–100%
  in 0.5% steps. The service restored 5.0% and verified fresh readback `0x0a`.
- Advancing Graticules → SA Horz End once changed byte `0x53` from `0xbe` to
  `0xbf`, matching 95.0% → 95.5%. The web and Companion setters accept
  0–100% in 0.5% steps. The service restored 95.0% and verified fresh readback
  `0xbe`.
- Advancing Graticules → SA Vert End once changed byte `0x54` from `0xbe` to
  `0xbf`, matching 95.0% → 95.5%. The web and Companion setters accept
  0–100% in 0.5% steps. The service restored 95.0% and verified fresh readback
  `0xbe`.
- Advancing Graticules → ST Horz Start once changed byte `0x56` from `0x14` to
  `0x15`, matching 10.0% → 10.5%. The web and Companion setters accept
  0–100% in 0.5% steps. The service restored 10.0% and verified fresh readback
  `0x14`.
- Advancing Graticules → ST Horz End once changed byte `0x58` from `0xb4` to
  `0xb5`, matching 90.0% → 90.5%. The web and Companion setters accept
  0–100% in 0.5% steps. The service restored 90.0% and verified fresh readback
  `0xb4`.
- Advancing Graticules → ST Vert Start once changed byte `0x57` from `0x14` to
  `0x15`, matching 10.0% → 10.5%. The web and Companion setters accept
  0–100% in 0.5% steps. The service restored 10.0% and verified fresh readback
  `0x14`.
- Advancing Graticules → ST Vert End once changed byte `0x59` from `0xb4` to
  `0xb5`, matching 90.0% → 90.5%. The web and Companion setters accept
  0–100% in 0.5% steps. The service restored 90.0% and verified fresh readback
  `0xb4`.

### MD-LX output mode verification

With the HX feeding both LX inputs and the LX HDMI output feeding the Mac
capture chain, each mode write returned a fresh matching mode label and the
capture preview continued to show the Mac image:

- `Auto Select`
- `SDI to HDMI / HDMI to SDI`
- `SDI to HDMI and SDI`
- `HDMI to HDMI and SDI`

The original `HDMI to HDMI and SDI` mode was restored and read back. Both inputs
were then confirmed locked again at the LX (HDMI `HD 1920x1080i59.94`), with
the service online and USB discovery clear.

### MD-LX behavior with SDI unlocked

With a valid Mac HDMI signal feeding the LX and no signal on its SDI input, the
capture chain showed:

- `Auto Select`: HDMI picture remained visible.
- `SDI to HDMI / HDMI to SDI`: HDMI capture went black.
- `SDI to HDMI and SDI`: HDMI capture went black.
- `HDMI to HDMI and SDI`: HDMI picture recovered after a brief black interval.

The original `HDMI to HDMI and SDI` mode was restored. The HX SDI output was
returned to its scaler source; after relock, the LX reported both HDMI and SDI
inputs locked. This records observed output behavior, not a guarantee about
every device firmware revision or lock-transition timing.

### MD-LX behavior with HDMI unlocked

With the HX SDI output continuing to feed a locked LX SDI input, the HX HDMI
output was temporarily routed from its unlocked SDI input. The LX then reported
SDI locked and HDMI `Unlocked`. QuickTime capture showed:

- `Auto Select`: Mac picture remained visible.
- `SDI to HDMI / HDMI to SDI`: Mac picture remained visible.
- `SDI to HDMI and SDI`: Mac picture remained visible.
- `HDMI to HDMI and SDI`: capture went black.

The HX HDMI output was restored to Scaler/TPG while the LX remained in its
original `HDMI to HDMI and SDI` mode. The LX HDMI input relocked at
`HD 1920x1080i59.94`; capture returned to the Mac picture after a brief black
interval. The HX route, LX mode, and both locked LX inputs are confirmed
restored.

On 2026-11-17, both LX inputs were driven from the HX's unlocked SDI input.
After the transition settled, the LX reported SDI and HDMI `Unlocked`. Each of
the four LX output modes passed fresh readback while both inputs remained
unlocked. The original HX routes and `HDMI to HDMI and SDI` mode were restored;
the LX HDMI input relocked at `HD 1920x1080i59.94` and the SDI input remained
unlocked, matching the restored HX SDI-input route. Video behavior during this
simultaneous-loss pass was not captured.

On 2026-11-17, a read-only 30-second service poll sampled status 16 times.
Both `CLD001` and `LXA001` stayed online in every sample, and discovery
reported no errors. The final inputs were HX HDMI `3G-A 1920x1080p50` and SDI
unlocked; LX HDMI `HD 1920x1080i59.94` and SDI unlocked. The HX test generator
was Off, both test-audio outputs were Off, and the LX was in
`HDMI to HDMI and SDI` mode. The web panel showed two available devices.

Also on 2026-11-17, the HX scaler output was changed from
`HD 1920x1080i59.94` to `HD 1280x720p50` (code 6). The service read back the
new HX format, and the LX HDMI input reported locked at `HD 1280x720p50` with
no discovery error. Restoring the HX scaler to `HD 1920x1080i59.94` (code 13)
restored the LX HDMI lock and format to `HD 1920x1080i59.94`. This verifies a
live format change and recovery through the HX-to-LX HDMI path; capture-picture
appearance was not observed during this check.

With the live QuickTime capture window available, the restored Mac picture and
HX UMD overlay were observed through the HX → LX chain at 1080i59.94 and saved
as `evidence/hx-lx-live-1080i-umd-2026-11-17.jpg`. The HX test generator was
then enabled at Red 100% (pattern code 22); QuickTime showed a solid red field
with the yellow UMD overlay while the LX HDMI input remained locked at
1080i59.94. That capture is saved as
`evidence/hx-lx-red-tpg-through-capture-2026-11-17.jpg`. TPG was returned Off,
pattern code 0 (`SMPTE HD Bars`) was restored, and QuickTime again showed the
Mac picture with the UMD overlay. Final service readback confirmed both
converters online, no discovery error, HX scaler at 1080i59.94, and LX HDMI
locked at 1080i59.94.

On 2026-11-17, the TBS encoder's enabled SRT listener at `192.0.2.30:9000`
was read as a caller from the Mac with VLC, bypassing the USB capture card. A
direct SRT still showed the Mac picture and yellow HX UMD overlay through the
HX → LX chain. The stream reader was stopped after the still was captured; no
TBS stream settings were changed. This was a historical visual check using the
TBS stream; SRT is not a project dependency or release requirement. With the HX
input
switched from HDMI 1080p60 to HDMI 1080i59.94, the LX relocked at
1080i59.94. A temporary Companion IN IMAGE ASPECT action changed code 0
(`Input`) to code 1 (`4:3 (1.333)`). The readback matched, and the frame
changed from a full-width 16:9 picture to a centered 4:3 picture with side
bars. A second Companion action restored `Input` and the full-width frame;
readback confirmed code 0. A temporary OUT IMAGE ASPECT action changed code 0
to code 1 (`AN or CC`), returned HTTP 200, and read back as code 1; the
original code 0 was restored and confirmed. Its visual effect was not
isolated because the video content advanced between stills. Both temporary
buttons were cleared. Both converters remained online at 1080i59.94 with no
discovery error.

After the next Companion package build, on 2026-11-17 both configured
connections were switched in place to decimator-net 0.1.47. The Companion
Connections page showed MD-HX and MD-LX enabled and OK at that version, with
their existing labels and serial assignments intact. The new read-only
**Load observed MD-HX defaults profile (JSON)** action was run from a temporary
button after updating the Pi web package. Companion reported `Loaded 77 mapped
settings for CLD001; no converter settings were changed`, and its JSON
variable contained the profile. The temporary button was cleared afterward.
No converter settings were changed during this check.

The Pi-hosted web Setup page was also opened on 2026-11-17. Its **Load
observed defaults into editor** button populated the editor with the same
MD-HX profile and all 77 steps; the separate **Apply profile** button was
not triggered. A later attempt to read a visual frame from the TBS SRT listener
was rejected with `Listener's backlog exceeded`; the reader was stopped without
changing encoder or converter settings.

On 2026-11-17, the existing MD-HX Companion connection ran a temporary button
with **Export current configuration profile (JSON)**. The live variables
reported `Exported 77 profile step(s) from CLD001`, an empty error, and the
JSON profile. This confirms the export action through the configured
connection; it did not write converter settings. The temporary button was
cleared afterward.

At 16:52 CST on 2026-11-17, the SRT listener still rejected new callers. A
read-only process check found an old VLC capture process from the earlier
Aspect audit, still running 56 minutes after its four-second limit and holding
the UDP caller socket. After that stale process was stopped, a new VLC caller
opened the TBS feed and saved five video-only frames. Two inspected frames
showed the program picture and the HX's yellow UMD overlay. The capture reader
was then stopped and a process check confirmed no SRT VLC reader remained.
No encoder or converter settings changed. This SRT troubleshooting is retained
as historical lab evidence; SRT is not part of the release scope.

Later on 2026-11-17, the MD-HX **Safe Action** graticule was enabled and
disabled through a temporary Companion action while viewing the TBS HDMI
preview. The ON frame showed a faint white boundary near the top of the
picture; the boundary disappeared after the Off write. The TBS text effect
was Off, so this was the HX output. Companion readback confirmed Safe Action
`no` and the original `White (Transparent 25%)` color after restoration. The
temporary button was cleared, and the program picture with its HX UMD overlay
remained visible. No other converter settings were changed.
