# Model support and verification matrix

Current gateway: **0.2.0b77**; pinned development driver: **decimctl 0.4+decimatornet.3**.

## Read this first

- **Catalog**: a model-specific offline control inventory reconstructed from UCP 3.0.6. Names, visibility, control semantics and firmware gates can still differ. All 30 prefixes below appear in the catalog and passed model-level fixture integration checks; not every individual control is verified.
- **Driver mapping**: the installed patched driver's lookup contains a prefix. A read is attempted only when a recognized device is discovered; this does not certify that the read succeeds on actual hardware.
- **Legacy live routes**: existing MD-HX V2/MD-LX endpoints, restricted by prefix in the web service. They are not expanded UCP controls.
- **Read-only**: the generic live panel reports discovered data and disables write controls. Identity-only and error states are not full status reads.

## Which models can I use?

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
| New-model live reads/writes in b77 | No new physical tests for this build | Generic write capabilities stay disabled; candidate live reads require device-specific testing |

For complete per-prefix evidence, use the [static ledger](ucp-parity.md) and [per-control sweep](ucp-hardware-sweep.md). Those documents have their own statistical definitions; candidate controls, static sites, actual visible controls, and verified physical operations are not interchangeable.

## Safety boundaries

Use stock UCP on isolated, authorized hardware for known reversible tests from the sweep. Never program flash, change firmware, restore whole layout banks, reset factory defaults, or write EEPROM/identity data as part of the beta. The old legacy HX/LX setup/profile routes are historical functionality, not blanket permission to experiment with persistent settings.

Local fixture mode allows safe candidate edits on memory only. A field stays disabled if it is unmapped, ambiguous, unsupported, or cannot restore its baseline. Live layout loading/saving and persistence are not implemented in the generic panel.
