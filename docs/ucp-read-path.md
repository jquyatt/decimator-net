# UCP 3.0.6 ARM USB discovery

The public [synthetic layout fixture](../tests/fixtures/synthetic-layout-4windows.bin)
contains a fabricated four-window 512-byte payload. Recreate it independently
with `PYTHONPATH=src:. python tools/ucp_synthetic_layout_fixture.py NEW_OUTPUT`.
The waveform test generates
SPI pins from that payload and independently decodes the command/address and
geometry without liblz4 or a physical capture. This is an offline decoder test,
not evidence of hardware output or write support. The original bench material
remains private.

The current beta requires an offline fixture for every `--fleet-set`
operation. Earlier examples below document recovered command semantics.
See [the current checkpoint](ucp-parity.md) for the supported invocation,
coverage and verification limits. The existing `--fleet` scan still reads
connected devices and should only be used with explicit hardware authorization.

Run `decimator-net --fleet` for one JSON scan. This command opens supported
devices to read registers through decimctl. Close other USB controllers first.
A result of `identity_only` means the USB device was recognized but the installed
driver has no mapping for that prefix. A read error stays local to its device.
Historical note: the regular poller and web controls were unchanged at this discovery checkpoint. In b76 the standalone web service includes expanded read-only discovery; see [current support matrix](model-support.md). The earlier legacy control routes remain limited to their model family.

The ARM64 executable SHA-256 is
`e8f0e1834360defb9ad6702f333d5f9cddbb9aff21627b702222d2025c7ba900`.
Manual reconstruction of the loop at 0x10068f4dc through 0x10068f530 gives

    for index in range(30):
        record = 0x100e76208 + 24 * index
        if compare(string_at_pointer(record), candidate) == 0:
            variant = uint32(record + 20)
            break

The second pointer at +8 names the model. Both strings are UTF-16LE.
The meaning of the word at +16 is unresolved. The variant alone does
not establish register compatibility. The fleet command uses the first
three serial characters and checks the manufacturer or USB description.

The model table comes from UCP. The register reads and field definitions
come from decimctl. Converter inputs are numbered in driver order.
Multiviewer codes are masked register values, including the window count
code, which should not be interpreted as a literal count. Hardware validation
is pending.

## Local version inventory

A case-insensitive UCP filename search under the user home and /Applications
found two apps (workspace and /Applications) and two DMGs (workspace and
Downloads), all named UCP 3.0.6 ARM. No additional matching executable or
installer paths appeared in the repository's reachable Git history.
A second pass with `python3 tools/ucp_inventory.py ~/Documents ~/Downloads
~/Desktop /Applications ~/Applications "$PWD"` checked 213 app metadata
files and 143 ZIP paths by executable name, bundle identifier and archive
entry name. It found the same four paths. Three FreeShow backups had
invalid ZIP directories. Remaining gaps include inaccessible folders,
renamed standalone executables and archives inside archives.

Both executables match the digest above. Both UCP.DAT files have SHA-256
`dcb6864ac834ec178003d61ade8eaa6f9c742d36216bc0163766920c43d98267`.
Both DMGs have SHA-256
`b105b11ddb93e114505a54ec2f0ea9e1d44c013ae83e2a7cc6f3f24cc4ad5d18`.
The workspace Info.plist reports 3.0.2 in both version fields, while
embedded build paths include UCP_V3.0.6. This is one observed executable
digest with conflicting labels. Offline HFS+ inspection of the workspace
DMG confirms the contained executable and UCP.DAT match the workspace app.
The Downloads DMG has the same image digest.

The [local manifest](evidence/ucp-local-manifest.json) records the workspace
bundle and DMG hashes, plist versions and executable architecture. Regenerate
it with `python3 tools/ucp_manifest.py 'UCP 3.0.6 ARM.app' 'UCP 3.0.6 ARM.dmg'`.
The tool also inspects app bundles inside ZIP files and supported HFS+ UDIF
images without mounting them. Other image formats and HFS overflow extents
are unsupported and reported as inspection failures. The inventory establishes
one distinct executable among the inspected bundles.

## FPGA transactions in the local decimctl driver

These details describe the driver. The tests exercise its byte sequences
with simulated FTDI responses. No physical USB trace was available.

1. Reset FTDI, set 3,000,000 baud, 4096-byte read chunks, latency 1 ms
   and RTS/CTS. Set bit modes (0,0), (0,4), exchange 48 hex and set
   (0x48,4). Bit 6 clocks and bit 3 carries data. Each transfer writes
   up to 256 bytes at a time and reads the same count back.
2. Start both commands with hex `00 40 00 40 48 48 40 00`. Encode
   (register << 1) | read as 16 big-endian bits. Send each bit MSB
   first as `00 40 00` for zero or `08 48 08` for one.
3. For writes, append payload bytes encoded identically and finish with
   `00 40 48`. The driver does not interpret a write acknowledgement.
4. For reads, flush and switch to (0x40,4). Exchange `00 40 40 00`
   per bit, sampling bit 3 of the third byte, MSB first. Exchange one
   zero, restore (0x48,4) and exchange `00 40 48`. A register snapshot
   reads 512 bytes starting at zero. The expected signature is ASCII GW.
5. Close by resetting bit mode to (0,0). Opening resets the FTDI interface.
   Avoid concurrent access from another controller.

## Experimental CLI writes

Use `decimator-net --fleet-set SERIAL CONTROL on` or replace on with off.
These affect device configuration and may disrupt live video. Test off air.
The CLI requires one matching USB serial and exact model description,
checks the opened identity, layout and signature, preserves other bits,
skips unchanged values and verifies the whole byte on fresh readback.
A failed verification does not imply rollback.

| Control | Serial prefixes | Offset / mask (hex) |
|---|---|---|
| psf-input | CLA CLB CLC CPA CPB CPC KPA | 20 / 01 |
| output-3g-b | CLA CLB CLC CPA CPB CPC KPA | 2c / 01 |
| flip-horizontal | CLA CLB CLC CPA CPB CPC KPA | 2d / 01 |
| flip-vertical | CLA CLB CLC CPA CPB CPC KPA | 2d / 02 |
| multiview | MQC MQD MDA MDB VFA VFB VLA VLB VPA VPB MPA MPB OAA OBA | 31 / 1f |

KPA's ctypes layout places OUT_3G_B and the flips at 2d and 2e,
one byte later than the driver's comments. The KPA control handlers independently establish 2c and 2d. CLI writes
use these byte offsets directly, bypassing the shifted structure fields.
The KPA output A/B call is 0x1006e19cc. Horizontal and vertical handlers
clear bits using masks fe and fd before calls 0x1006e21ac and 0x1006e22d0.
Shared structures establish candidate fields, not per-model firmware
support. Other UCP transactions, firmware maintenance, revision-specific
layouts and physical write behavior remain unverified.

## ARM64 and capture cross-checks

The preamble and address loop around 0x10068e950 emits the read command
through 0x100693f48. The receive path tests clock and data bits near
0x10068ec8c and 0x10068eca8. The write entry at 0x10068eec8 has 280
direct callers by instruction address. [Call index](evidence/ucp306-writes.csv)
records W3 and W4 constants in the preceding three instructions at 263 sites. The remaining 17 sites have runtime operands in [the expression map](../tools/ucp_expressions.py).
The expressions use t for sender tag and n for VFA capacity. Regenerate with
`otool -tvV U*/Contents/MacOS/ucp | python3 tools/ucp_writes.py`.
Individual call sites can be shared by models or refer to the same register.

At 0x10069f59c and 0x10069f6d4 the one-byte writes use registers 31 and
32 hex. Comparisons use the low two bits. CPA field names, source enums
and UI labels agree on SDI, HDMI and scaler codes 0, 1 and 2. For CLA,
CLB, CLC, CPA, CPB, CPC and KPA use `--fleet-set SERIAL sdi-output scaler`
or `--fleet-set SERIAL hdmi-output sdi`. Both accept sdi, hdmi or scaler.
The implementation preserves high bits. These writes are bench-unverified.

Offline FPGA register decoding expects a 512-byte read. In the observed protocol
the OUT clock begins at byte 46 and the IN payload at byte 37 of the
decompressed envelope. Strip FTDI two-byte packet status headers before reading
the sampled data. The raw capture and its transaction-specific provenance are
not distributed. This does not establish physical output or write support.

## Form reconstruction

Run `python3 tools/ucp_form.py U*/Contents/MacOS/ucp ucp-inspector.html`
and open the resulting file locally. The inspector reads 55 components
from TMainForm at file offset 0xfcc638, including design-time properties,
metadata for two embedded PNGs, menus, keyboard actions and event names. The inspector presents controls in its own layout and exposes original coordinates as metadata.
The inspector also lists 1,944 UTF-16 literals in the selected data region.
String filters are approximate address ranges.

## Dynamic UI trace

The preview generator also runs otool and traces constructor arguments. Class names
come from VMT pointers at offset 64. Recovered factories include labels,
buttons, edits, checkboxes, combo track bars, spin boxes, radio groups and combo boxes.
The tab constructor at 0x10067daf0 links captions to object slots. Three
paired or indirect loads and one nested scroll container require special
handling. The trace groups construction sites by code region.

| Family | Sites | Model coverage |
|---|---:|---|
| CPA | 169 | MD-HX CLA–CLC, MD-LX, MD-CROSS and MD-CROSS 2 |
| VFA | 233 | MD-QUAD 3, DMON and MC-DMON families |
| KPA | 214 | MD-HX CLD and CLE, MX-HX and 12G-CROSS |

The preview follows the serial comparison branches at 0x1006f1e38 for
all 30 prefixes. It checks the arguments to the three panel builders
against [the revision map](../src/decimator_net/variants.py). The same model
can use different panel builders. Panel identity alone does not determine
the driver's register layout.

The [control inventory](evidence/ucp306-control-inventory.json) links each
prefix to construction sites, tabs, handlers and candidate write operands.
Regenerate it with `python3 tools/ucp_coverage.py 'UCP 3.0.6 ARM.app/Contents/MacOS/ucp' docs/evidence/ucp306-control-inventory.json`.
It contains 616 shared construction sites. Counts describe sites, including
loops, and visibility remains approximate. Missing write evidence can indicate
a read-only field, an indirect callback or an unresolved mapping.

For a concrete list of resolved repeated VFA fields, run
`python3 tools/ucp_coverage.py docs/evidence/ucp306-control-inventory.json /tmp/vpa-fields.json --model VPA`.
The output includes row numbers, register addresses and masks or byte lengths.
It covers the recovered window, meter, flip and graticule fields. The tests
compare these addresses against the CLI mappings for every VFA prefix.
Other controls remain available as construction-site evidence in the inventory.

The capture decoder now validates FPGA command symbols, direction, trailers
and synchronous read clock samples. The general command decoder supports
multi-byte writes. Its tests use synthetic waveforms and the existing
512-byte read fixture.
The fixed-size SPI decoder also exposes the opcode, 24-bit address, outgoing
bytes and sampled incoming bytes for the observed waveform. Other SPI
transfer sizes and opcode semantics remain unresolved.

Across 34 family tabs, the preview applies a subset of CPA and KPA
visibility rules based on jump tables at 0x10069c374 and 0x1006d8f94
and visibility setters at 0x10069b568 and 0x1006d687c. For example, the
LX omits scaling and the CLD does not show genlock. The VFA builder stores
W2 at object offset 4c. The preview repeats routing, UMD, geometry and
flip fields by this capacity. The number currently active can be smaller.
Other visibility branches, firmware conditions, enabled states, ranges,
dynamic captions and pixel coordinates remain incomplete. Static site
counts include conditional paths.
1,677 of 1,679 option slots have candidate text. The linear trace does not
execute branches. Event candidates use nearby ADR instructions, then scan
up to the first return or 4096 bytes for direct writes. Check individual
handler logic before treating an association as a command. The preview
never sends USB commands.

## Shared register 33 hex

Use the following values with `--fleet-set`. The fleet scan also returns
decoded fields under `controls`. Unrecognized bit patterns return null.

| Field | Accepted values in code order | Mask | KPA call |
|---|---|---|---|
| scaler-source | sdi, hdmi | 01 | 0x1006e125c |
| scaler-reference | source, free-run, sdi, hdmi | 06 | 0x1006e13c4 |
| genlock | off, if-present, always | 18 | 0x1006e150c |

The first two apply to the same prefixes as SDI and HDMI routing. Genlock
is KPA only. Codes shift left by 0, 1 and 3 bits respectively. The KPA
source selector at 0x1006e1658 uses bits 5 and 6. The CLI leaves these
alone pending confirmation of which physical references apply to the device.

## VFA window writes

Use `decimator-net --fleet-set SERIAL window-N-FIELD VALUE` with a one-based
window number N and a field below. These are experimental device writes.
The CLI uses the model capacity as an upper bound, verifies the selected
serial and layout, then compares the entire modified byte or text block
against a fresh snapshot. For the formulas below, i is N minus one.

| Field | Values | Register in hex | Evidence |
|---|---|---|---|
| source | 1 through capacity | 38 + floor(i/2) | 0x1006c8bf0, low nibble for even i and high for odd, zero-based input |
| umd | on, off | 63 + floor(i/8) | 0x1006c8eb8, bit i modulo 8 |
| text | 0–16 printable ASCII characters | 100 + 16i | 0x1006c90d8, zero-filled by 0x10068a4ec |
| tsl | 0–127 | 40 + i | 0x1006c921c, seven low bits |

The text helper copies the low byte of each UTF-16 code unit. The CLI
limits input to printable ASCII to avoid lossy conversion. TSL preserves
the high bit. The separate event at 0x1006c9324 targets 300 or 301 with
a single-bit payload and is excluded from the TSL address operation.
Nothing here establishes that every firmware enables every control.

## Offline capture decoding (private, opt-in)

If you are authorized to inspect a local private capture and have liblz4,
`python3 tools/ucp_pcap.py PATH_TO_CAPTURE.pcap` decodes the observed little-endian
USER0 PCAP format and one IPv4 TCP connection, reassembles directions, checks
overlaps, expands LZ4 blocks and pairs requests/completions by operation ID.
It does not replay anything on hardware. Do not upload captures or raw outputs.
The optional `DECIMATOR_PRIVATE_PCAP` test is disabled unless explicitly set.

For the fixed-size SPI layout read, the output bit on mask 10 hex gives opcode
and address; the input index is 67 and bit 0 is sampled MSB-first, advancing
two samples per bit. The public waveform regression builds these pins from
the fabricated geometry payload rather than retaining samples from hardware.

The jump table at 0x1006a6aac and arithmetic at 0x1006a69bc produce
this relative offset for window count n, mode m and layout slot s.
Modes and slots are zero-based.

    0x4000 * n * (n - 1) / 2 + 128 * n * (32 * m + s)

With the observed flash base a00000 hex, n=4, m=3 and s=1 yield a24200
hex. This is a calculated example for the synthetic Layout 2 fixture. The base is device-dependent.

Each 128-byte window record begins with four 11-bit little-endian fields
at offsets 0, 11, 22 and 33 bits. UCP's packing routine at 0x1006a6d10
uses left, inclusive right, top and inclusive bottom. The resulting windows
tile 1920 by 1080 exactly. The inspector's MQD Layouts tab displays them.
The offline geometry encoder preserves bits outside that rectangle.
Other fields and device-side flash programming remain unverified.

### Staged tally fields and SPI programming

The Tallies controls at 0x1006b5344, 0x1006b53b8 and 0x1006b542c
update the layout buffer. The Enter handler at 0x1006c8760 refreshes the
buffer; the Layouts Write handler at 0x1006c56e0 calls the SPI writer.
The serializer at 0x1006a6d10 stores the following values in each 128-byte
record. Bit offsets are little-endian within the record.

| Stored field | Four-window model offset | Other model offset | Width |
| --- | --- | --- | --- |
| tally-x-offset | 1f3 | 220 | 11 bits |
| tally-y-offset | 1fe | 22b | 11 bits |
| tally-size-code | 209 | 236 | 6 bits |

The refresh routine at 0x1006bfc38 displays the stored position values
directly and adds one to the stored size code. The commit routine at
0x1006bf7e0 subtracts one from the displayed size. The
[size trace](evidence/ucp306-tally-size-trace.json) records the relevant ARM
instructions. Offline layout controls expose the displayed size from 1 to 64
and retain the stored-code controls for inspection. All other bits are preserved.
Use `python3 tools/ucp_layout_edit.py payload.bin --capacity 4` to inspect
records. Supply `--changes changes.json --output edited.bin` to edit a copy.
Changes use zero-based window indices and the stored field names above.

The offline fixture also exposes Show Border and Show Aspect as local preview
preferences. Its status includes `layout_preview.svg` with illustrative window
outlines and geometric aspect ratios. These do not simulate source aspect,
stock border widths or device rendering. The preferences never change the
layout payload or register image.

The [layout column trace](evidence/ucp306-layout-unlabeled-trace.json)
associates Left X, Right X and Bar Width with the serialized fields through
their native column positions and refresh/commit routines. The third column
remains unidentified. Its stored value is available as read-only feedback.
Offline edits require an explicit catalog mode and a baseline that the native
validator would leave unchanged. Requests that would trigger native clamping
are rejected to preserve adjacent fields and exact restore. The
[native comparison](evidence/ucp306-layout-columns-check-v1.json) covers 3,350
generated records. The captured values pass under the caller-supplied 1920x1080
mode in the fixture test. The capture alone does not establish that mode.

The [unlabeled selector trace](evidence/ucp306-layout-selectors-unlabeled-v1.json)
recovers the native menu strings for fields at runtime offsets 0x24, 0x30
and 0x59. The fixture exposes these and the five other traced unlabeled fields
as read-only feedback. Their stored codes are visible without assigning
unconfirmed column headings or enabling edits.

The direct SPI path at 0x100690454 erases sectors and programs pages using
0x10069078c. The handlers at 0x100694c68 and 0x100694460 show write enable
06, erase d7 or d8, page program 02, and status 05 polling with mask 03.
The offline planner requires complete original and replacement sector images,
preserves unchanged sectors, and includes readback verification. Run
`python3 tools/ucp_spi_plan.py original.bin replacement.bin --address 0xa00000
--erase-opcode 0xd7 --sector-size 0x1000` to emit logical commands as hex.
The example geometry must be confirmed for the device. The planner performs
no USB operations. The alternate FPGA-assisted flash path and physical
programming remain unverified.

## VFA output selection

UCP's handler at 0x1006c2180 encodes MultiViewer as zero and input N as
2N − 1 in the low five bits of register 31 hex. The fleet CLI accepts
`output multiview` or `output N`. The `multiview off` shortcut retains
an existing full-screen selection or selects input 1. The handler at
0x1006c23d4 writes the zero-based window count to 35 hex. The handler at
0x1006c24d8 writes the zero-based layout index to 36 hex.

Ghidra imported the ARM64 executable and produced pseudocode for 557
recognized functions in the range 0x100689220 through 0x1006f2f13.
The local analysis project is at `/private/tmp/decimator-gh306/project`.

## VFA reference, audio and tally

The fleet CLI accepts the values below. Audio window selection is bounded by
the model capacity. Writes preserve bits outside the selected mask.

| Control | Values | Register / mask (hex) | Handler |
|---|---|---|---|
| multiview-reference | free-run, 1, 2, 3, 4 | 33 / 07 | 0x1006c261c |
| multiview-audio | Window number starting at 1 | 37 / 0f | 0x1006c2510 |
| audio-source-id | off, five-seconds, always | 37 / 30 | 0x1006c2994 |
| tally-transparency | 0, 25, 50 percent | 6f / 03 | 0x1006c2be0 |

The reference callback accepts codes 0, 1, 3, 5 and 7. The constructor
shows Free-run and Window 1. Visibility of the other choices remains
unconfirmed. Audio uses a zero-based index.
The ID codes are 00, 10 and 20 hex. The transparency codes are 3, 2 and 1.
The tally target handler at 0x1006c2aa4 varies its mask by model flags.
The revision map and the OBA ambiguity are described below.

## VFA tally target

Panel initialization at 0x1006b9dc0 adds Border first and Tally Boxes last.
Outside Safe Action appears between them except on MQC and MQD. Those
two revisions use mask 01 at register 57 hex. Other supported revisions
use mask 03. MDA, MDB, MPA and MPB hide the control.

The fleet CLI accepts `--fleet-set SERIAL tally-target border` and
`tally-boxes` on the supported revisions. It also accepts
`outside-safe-action` where it appears in the menu. OBA shows three
entries but its handler masks them to one bit, causing Tally Boxes and
Border to share a value. The inspector shows those entries and the CLI
excludes OBA from tally target writes until hardware resolves the alias.

| Prefixes | Menu order | Mask | Writable |
| --- | --- | --- | --- |
| MQC, MQD | Border, Tally Boxes | 01 | yes |
| VFA, VFB, VLA, VLB, VPA, VPB, OAA | Border, Outside Safe Action, Tally Boxes | 03 | yes |
| OBA | Border, Outside Safe Action, Tally Boxes | 01 | no |
| MDA, MDB, MPA, MPB | hidden | — | no |

The handler masks the selected menu index before writing one byte at 57 hex.
For OBA the resulting codes are 0, 1 and 0. The inventory records both
the menu indices and masked codes under each model's `tally_target`.

## Converter graticules

The CPA cross and KPA panel constructors expose Safe Action, Safe Title
and Centre Cross. The corresponding enable bits are bit 0 at 50, 55 and 5a
hex. Their colour codes occupy bits 1–5 of the same bytes. Outside Safe
Action colour uses the low five bits at 5b. The two rectangles use four
half-percent bytes each at 51–54 and 56–59, in X start, Y start, X end,
Y end order. The CLI preserves unrelated bits and checks the paired
10-percentage-point spacing.

The `graticule-preset` action accepts `anamorphic`, `letterbox` and
`pillarbox`. The binary handlers write the two four-byte rectangles
separately. The CLI follows that sequence and verifies both blocks.
A failure after the first write can leave a partial update.
These mappings are based on the ARM handlers and simulated tests.
Physical verification remains outstanding.

## Converter text and audio meters

The CPA and KPA panel constructors share the following register layout.
The inspector links each control to its write handler. Addresses are hex.

| Controls | Registers |
| --- | --- |
| Input format and colours | 40–42 |
| No-signal colours | 43–44 |
| Text enable and colours | 45–47 |
| Audio groups, style and scale | 60–62 |
| Meter margin, thickness and reference | 63–64 |
| Yellow and green thresholds | 65–66 |
| Text, up to 16 ASCII characters | c0–cf |

The text action writes a zero-padded 16-byte buffer. The CLI reads the
full FPGA address space when the driver's typed register view ends before
the requested field. Writes are followed by register readback. These
controls have simulated coverage and still require physical verification.
Some UCP prefixes lack a matching `decimctl` device type, so discovery
reports their identity and the CLI cannot open them for writes.

## VFA graticule enables

The graticule checkbox handler at 0x1006cb758 computes the byte address
as `0x69 + 2*(tag % 3) + ((tag / 3) >> 3 & 1)` and the bit as
`1 << ((tag / 3) & 7)`, using integer division. The constructor at
0x1006b1e24 assigns three consecutive tags per row. The three aspect
buttons are labelled Anamorphic, 16:9 LB on 4:3, and 4:3 PB on 16:9.
The CLI uses the names `graticule-anamorphic`, `graticule-letterbox`
and `graticule-pillarbox` for the corresponding columns, for example
`--fleet-set SERIAL window-9-graticule-letterbox on`.
This column naming is inferred from the adjacent preset buttons. The
bit addressing is established by the handler. Hardware readback and
visual verification remain outstanding.

The All On and All Off buttons share handler 0x1006cabfc. The CLI
exposes `graticule-all-anamorphic`, `graticule-all-letterbox` and
`graticule-all-pillarbox` with `on` and `off` values. These operations
update the two-byte bank while preserving rows beyond the model capacity.
Readback reports `mixed` when active rows differ.

The geometry handler at 0x1006cc018 writes one byte at `0x80 + tag`.
The constructor assigns eight fields per row in X start, Y start, X end,
Y end order, repeated twice. Values are stored in half-percent units.
The CLI exposes these as `window-N-graticule-R-x-start` and corresponding
Y start, X end and Y end fields, with R equal to 1 or 2. The handler
updates the paired field's limit by 10 percentage points. The CLI checks
that spacing against the current register snapshot before writing.
The rectangle numbers follow construction order. Their visual meaning
and hardware behavior remain unverified.

## VFA per-window flip

The state refresh routine at 0x1006bbe84 reads the horizontal and vertical
checkboxes from bit i in registers 0a and 0c hex for zero-based window i
on the four-window revisions. The common write handler calls the FPGA
writer at 0x1006cc680. Visibility setup at 0x1006b9dc0 gates the Flip tab
to MQC, MQD, MDA, MDB and OBA. The inspector applies the same gate.

Use `--fleet-set SERIAL window-4-flip-horizontal on` or
`--fleet-set SERIAL window-4-flip-vertical off`. The CLI validates the
revision and window number and preserves neighboring window bits.

## VFA colour selectors

The Colours tab constructors and ten write handlers at 0x1006cc6c0
through 0x1006cd134 agree on these CLI fields. Values follow the extracted
menu order. The CLI preserves bits outside each field mask.

| CLI control | Register / mask (hex) |
|---|---|
| background-colour | 54 / 07 |
| border-colour | 55 / 07 |
| umd-foreground | 60 / 1f |
| umd-background | 61 / 1f |
| format-foreground | 51 / 1f |
| format-background | 52 / 1f |
| outside-safe-action-colour | 65 / 1f |
| safe-action-colour | 66 / 1f |
| safe-title-colour | 67 / 1f |
| centre-cross-colour | 68 / 1f |

The solid colours are black, blue, green, cyan, red, magenta, yellow and
white, codes 0–7. Overlay values are `none` (code 0) or a colour with
a transparency suffix of `-50`, `-25` or `-0`. Their code bands start
at 8, 16 and 24. For example, `--fleet-set SERIAL umd-foreground white-0`
writes 31 to the low five bits of register 60 hex.

## VFA HDMI outputs and loop enables

The visibility routine at 0x1006b9dc0 shows the common HDMI type selector
on VFA models other than OAA and OBA. It enables four individual HDMI
type and source pairs and two loop selectors on MDA and MDB.

| CLI field | Revisions | Register / mask (hex) |
|---|---|---|
| hdmi-type | VFA except OAA and OBA | 30 / 07 |
| hdmi-N-type | MDA, MDB | 20 + (N − 1) / 38 |
| hdmi-N-source | MDA, MDB | 20 + (N − 1) / 07 |
| loop-1-to-2 | MDA, MDB | 24 / 01 |
| loop-3-to-4 | MDA, MDB | 24 / 02 |

N runs from 1 to 4. Type values in code order are dvi, rgb-2ch,
ycbcr444-2ch, ycbcr422-2ch, rgb-8ch, ycbcr444-8ch and ycbcr422-8ch.
Source values in code order are 1, 2, 3, 4 and multiview. Loop values are
off and on. The writers are at 0x1006c17e0, 0x1006c19ac, 0x1006c1adc
and 0x1006c1c04. The CLI preserves the other fields in each byte.

## VFA test signals

UCP gates the test pattern and audio controls on VFA flag 54, which is
set for MQC. The 54 pattern choices are ordered as shown in the inspector.
CLI pattern numbers are one-based. The device encodes index N − 1 in
bits 1 through 6 of register 0e hex. Bit 0 enables the pattern. The handlers
are at 0x1006c1c3c and 0x1006c1d60. The audio handler at 0x1006c1e74 writes
values off, tone, mixed and split as 0–3 at register 0f hex.

The VFA A/B selector at 0x1006c1f7c writes bit 0 of register 58 hex.
Use `vfa-output-3g-b on` for B and off for A. Visibility follows the
UCP flags and excludes MDA, MDB, MPA and MPB.

## VFA multiview output format

The format list is built at 0x1006b9dc0 and written by the handler at
0x1006c21b8 to the low five bits of register 32 hex. The full menu has
26 entries and uses their zero-based positions directly. MDA, MDB, MPA
and MPB omit the five PSF formats. On those revisions, UCP encodes
menu index i as i for 0–4, i + 5 for 5–15, and i + 7 for 16–20.
The inspector displays each recovered register code alongside its format.

Use `--fleet-set SERIAL multiview-format 1080p60`. This writes code 23
on a full-menu revision and code 25 on a compact-menu revision. The CLI
returns null for readback codes outside the revision's known menu.

## VFA setup controls

The Setup panel visibility routine at 0x1006b9dc0 hides both display
timers on MQC, OAA and OBA. The inspector and CLI apply that same rule.

| CLI control | Register / mask (hex) | Accepted values in code order |
|---|---|---|
| lcd-off-time | 5a / 07 | 5s, 15s, 30s, 1m, 5m, 10m, 30m, never |
| return-to-status-time | 5b / 07 | 5s, 15s, 30s, 1m, 5m, 10m, 30m, never |
| demo-cycle-type | 5c / 03 | none, output-select, windows, layouts |
| demo-cycle-time | 5d / ff | 1–256 seconds, encoded as seconds minus one |
| auto-save | 5e / 01 | off, on |

The handlers are at 0x1006ce6f8, 0x1006ce7fc, 0x1006cea14,
0x1006ceb18 and 0x1006ce900 respectively.

## VFA audio meter setup

UCP hides the A.M. tab on MPA and MPB via the 16SL flag at object offset
52 hex. The fleet writes below follow that restriction. The handlers at
0x1006ca060 through 0x1006ca72c pack the global meter options into two
registers. Each CLI operation preserves the other fields in the byte.

| CLI control | Register / mask (hex) | Values |
|---|---|---|
| meter-combination | 7c / 06 | bar-and-float, bar, float |
| meter-transparency | 7c / 18 | 0, 25, 50 |
| meter-show-scale | 7c / 01 | off, on |
| meter-scale | 7c / e0 | aes-ebu, vu, extended-vu, bbc, ebu, din, nordic |
| meter-bar-ballistics | 7d / 03 | vu, iec1, iec2 |
| meter-float-ballistics | 7d / 0c | vu, iec1, iec2 |
| meter-reference-level | 7d / 30 | -20, -18, -15 |

Combination codes are 6, 2 and 4. Transparency codes are 18, 10 and 08
hex. Scale, ballistics and reference values use zero-based menu indices
shifted into their fields. The per-window left and right pair handler
writes at 0x1006ca020. Four- and sixteen-window models pack two windows
per byte. Other models use separate nibbles in one byte per window.

Use `--fleet-set SERIAL window-N-meter-left CODE` or
`window-N-meter-right`. The CLI accepts UCP radio indices 0–2 on
four- and sixteen-window models and 0–4 on other meter-enabled models.
For zero-based window i, the packed address is 70 hex + floor(i/2).
The left and right shifts are 4(i mod 2) and 4(i mod 2) + 2 respectively.
The unpacked address is 70 hex + i, with shifts 0 and 4.
The refresh path at 0x1006bbe84 independently confirms the masks.
The inspector labels these options by code pending verification of the
dynamic captions.

### Audio meter thresholds

`meter-yellow-start` and `meter-green-start` take magnitudes in the
0–100 range in 0.5 dB steps, matching the UCP controls labeled in −dBFS.
For example, `--fleet-set SERIAL meter-yellow-start 18.5` sets the
threshold to −18.5 dBFS. The handlers at 0x1006ca884 and 0x1006caa60
multiply by two and write the full byte at 7e and 7f hex respectively.
The refresh path divides that byte by two. The constructor calls at
0x1006b70c0 and 0x1006b7184 pass 0 and 100 as bounds. MPA and MPB hide
the audio meter tab and are excluded from these writes.

## Offline layout overlap inspection

Use `decimator-net --layout-inspect payload.bin --layout-capacity 4` on a
decoded layout payload containing one 128-byte record per window. The result
includes intersecting window pairs using one-based indices. Adjacent edges
are permitted. Overlay collisions are not checked. The command reads a local
file only and performs no device operations.
