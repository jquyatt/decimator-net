# Model support and verification matrix

Current staged gateway: **0.2.0b78**; pinned development driver: **decimctl 0.4+decimatornet.3**.

## Read this first

- **Catalog**: a model-specific offline control inventory reconstructed from UCP 3.0.6. Names, visibility, control semantics and firmware gates can still differ. All 30 prefixes below appear in the catalog and passed model-level fixture integration checks; not every individual control is verified.
- **Driver mapping**: the installed patched driver's lookup contains a prefix. A read is attempted only when a recognized device is discovered; this does not certify that the read succeeds on actual hardware.
- **Legacy live routes**: existing MD-HX V2/MD-LX endpoints, restricted by prefix in the web service. They are not expanded UCP controls.
- **Read-only**: the generic live panel reports discovered data and disables write controls unless an exact serial is selected for mapped hardware beta. Identity-only and error states are not full status reads.

## Which models can I use?

The default live behavior below is unchanged. Opt-in mapped writes are provided by `--hardware-beta SERIAL` when the driver, current firmware signature and baseline support an individually reversible field. See the candidate coverage table below. A count is an offline estimate, not certified hardware capability.

Look at the **first three characters** of the device's serial number to identify the prefix; do not share the full serial in a report.

| Model | Prefixes (catalog + fixture) | Driver mapping in .3 | Live web behavior |
| --- | --- | --- | --- |
| MD-HX, original revisions | CLA, CLB, CLC | Yes | Generic read-only |
| MD-HX V2 family | CLD | Yes | Existing MD-HX legacy routes |
| MD-HX, later prefix | CLE | No | Legacy route family is allowlisted, but driver read/write not supported by this wheel |
| MX-HX | CLF | No | Identity-only; generic read-only |
| MD-CROSS | CPA | Yes | Generic read-only |
| MD-CROSS 2 | CPB, CPC | Yes | Generic read-only |
| MD-CROSS 2 | CPE | No | Identity-only; generic read-only |
| MD-LX | LXA, LXB | Yes | Existing MD-LX legacy routes |
| MD-LX | LXC, LXD | No | Legacy route family is allowlisted, but driver read/write not supported by this wheel |
| 12G-CROSS | KPA | Yes | Generic read-only |
| 12G-CROSS | KPB | No | Identity-only; generic read-only |
| MD-QUAD 3 | MQC | Yes | Generic read-only |
| DMON-QUAD | MQD | Yes | Generic read-only |
| DMON-4S | MDA, MDB | Yes | Generic read-only |
| DMON-6S | VFA, VFB | Yes | Generic read-only |
| DMON-12S | VLA, VLB | Yes | Generic read-only |
| DMON-16S | VPA, VPB | Yes | Generic read-only |
| DMON-16SL | MPA, MPB | Yes | Generic read-only |
| MC-DMON-9S | OAA | Yes | Generic read-only |
| MC-DMON-QUAD | OBA | Yes | Generic read-only; ambiguous tally choices disabled |

There are **24 driver-mapped prefixes and 6 catalog-only prefixes** in the exact .3 wheel. The independent fleet CLI returns `identity_only` when the prefix is unmapped; the legacy MD-HX/MD-LX poller can report the affected model as offline/error instead. An identity-only record is not a missing USB device or a confirmed register read. Models absent from the catalog have not been assessed by this beta.

## What has actually been tested?

| Layer | Evidence | Interpretation |
| --- | --- | --- |
| Static catalog | 616 unique construction sites; 2,526 inferred interactive occurrences, 30 prefixes | Controls can be located or represented in the offline evidence model; not a complete stock menu or a live capability declaration |
| Synthetic companion integration | 2,540 action round trips and 4,496 feedback definitions across 30 prefixes | Local API behavior with fabricated data, not hardware effects |
| Browser fixture | Actual b76 tabs for CLD, LXA, KPA, MQD, MQC; 46 main views and two previews; 15 reversible edits, invalid geometry and disabled persistence checks | Operator UI and local readback/restore, no physical video |
| Automated gateway suite | 263 passed, 16 optional native-evidence tests skipped (279 total) | Offline regression and compatibility checks of the staged wheel's source |
| Previous legacy bench | [HX/LX historical verification](control-coverage.md) | Samples of actual prior hardware behavior only; device revision and firmware matter |
| New-model live reads/writes in b78 | No new physical tests for this build | Opt-in mapped write capabilities require model, current register version and valid baseline; physical behavior requires device-specific testing |

For complete per-prefix evidence, use the [static ledger](ucp-parity.md) and [per-control sweep](ucp-hardware-sweep.md). Those documents have their own statistical definitions; candidate controls, static sites, actual visible controls, and verified physical operations are not interchangeable.

## Safety boundaries

Use the serial-specific hardware beta on isolated, authorized hardware for candidate reversible tests. Independent video observation (and stock UCP comparison only when the gateway is stopped) is required for physical validation. Never program flash, change firmware, restore whole layout banks, reset factory defaults, or write EEPROM/identity data as part of the beta. The old legacy HX/LX setup/profile routes are historical functionality, not blanket permission to experiment with persistent settings.

Local fixture mode allows safe candidate edits on memory only. A field stays disabled if it is unmapped, ambiguous, unsupported, or cannot restore its baseline. Live layout loading/saving and persistence are not implemented in the generic panel.

## b78 candidate physical-write coverage

Counts below use a fabricated 512-byte GW register image at version 1.2, Auto Save Off where known, valid graticule geometry and sentinel adjacent bits. Actual firmware and values can disable further controls; each currently exposed candidate is tested with fake USB for one alternative and exact byte restoration. No new physical hardware qualification.

| Prefix | Model | Candidate fields | Decoded rows |
|---|---|---:|---:|
| CLA | MD-HX | 34 | 41 |
| CLB | MD-HX | 34 | 41 |
| CLC | MD-HX | 34 | 41 |
| CLD | MD-HX | 67 | 100 |
| CLE | MD-HX | 0 | 100 |
| CLF | MX-HX | 0 | 100 |
| CPA | MD-CROSS | 67 | 82 |
| CPB | MD-CROSS 2 | 68 | 82 |
| CPC | MD-CROSS 2 | 68 | 82 |
| CPE | MD-CROSS 2 | 0 | 82 |
| LXA | MD-LX | 3 | 7 |
| LXB | MD-LX | 3 | 7 |
| LXC | MD-LX | 0 | 7 |
| LXD | MD-LX | 0 | 7 |
| MQC | MD-QUAD 3 | 98 | 145 |
| MQD | DMON-QUAD | 97 | 147 |
| MDA | DMON-4S | 103 | 151 |
| MDB | DMON-4S | 103 | 151 |
| VFA | DMON-6S | 116 | 181 |
| VFB | DMON-6S | 116 | 181 |
| VLA | DMON-12S | 200 | 313 |
| VLB | DMON-12S | 200 | 313 |
| VPA | DMON-16S | 256 | 401 |
| VPB | DMON-16S | 256 | 401 |
| MPA | DMON-16SL | 214 | 321 |
| MPB | DMON-16SL | 214 | 321 |
| KPA | 12G-CROSS | 86 | 102 |
| KPB | 12G-CROSS | 0 | 102 |
| OAA | MC-DMON-9S | 155 | 241 |
| OBA | MC-DMON-QUAD | 93 | 141 |

Total: **2,685** currently eligible synthetic-baseline candidate fields across 24 driver-mapped prefixes. Six prefixes have no pinned driver support. These are individual field counts, not all option permutations.

Always excluded: unknown controls; non-restorable baseline; firmware/flash/reset/identity/EEPROM; Auto Save mutation; bulk/presets/layout banks; ambiguous tally and graticule columns; legacy aspect/range or format ambiguities. Where Auto Save exists, it must already be Off. MQC/OAA/OBA lack a mapped Auto Save switch; persistence is not characterized, so do not test before documenting your unit's behavior and restore every edit.

If firmware differs from the previously read version or the device identity/signature no longer matches, write is rejected. Any unverified rollback causes a session hold until operator inspection and restart.
