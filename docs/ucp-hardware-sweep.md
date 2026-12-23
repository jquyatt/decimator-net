# UCP hardware verification sweep

The [machine-readable plan](ucp-hardware-sweep-v1.json) lists source sites and
dispositions for each prefix. Counts are inferred control instances, not confirmed
visible controls. Candidate status requires model and firmware confirmation.

## One sweep per device

1. On an authorized off-air unit, record prefix, revision, firmware, UCP version and wheel hash.
2. Confirm the stock label, model visibility and menu. Record the exact baseline and adjacent fields.
3. Stop stock UCP. In b78 opt-in hardware beta mode for this exact serial, select an eligible mapped candidate; change one value and obtain independent physical output proof. If stock UCP comparison is needed, first stop the gateway.
4. Restore the exact baseline and verify affected and adjacent fields. Stop if restoration fails.
5. Record pass, fail, inconclusive or not-tested locally. Skip destructive, persistent, unknown and unavailable controls.

Bulk meter and preset changes require a known, exactly restorable baseline.
Skip mixed or custom baselines for those actions. Local-only layout controls
require a supplied local layout fixture. Do not program flash or restore a whole bank.
Live operations require separate authorization.

## Model checklist

| Prefix | Model | Candidates | Conditional | Local only | Read-only | Disabled |
|---|---|---:|---:|---:|---:|---:|
| KPA | 12G-CROSS | 94 | 1 | 0 | 6 | 4 |
| KPB | 12G-CROSS | 94 | 1 | 0 | 6 | 4 |
| MQD | DMON-QUAD | 115 | 10 | 6 | 3 | 91 |
| CLA | MD-HX | 33 | 0 | 0 | 4 | 1 |
| CLB | MD-HX | 33 | 0 | 0 | 4 | 1 |
| CLC | MD-HX | 33 | 0 | 0 | 4 | 1 |
| CLD | MD-HX | 94 | 1 | 0 | 4 | 4 |
| CLE | MD-HX | 94 | 1 | 0 | 4 | 4 |
| LXA | MD-LX | 3 | 0 | 0 | 4 | 1 |
| LXB | MD-LX | 3 | 0 | 0 | 4 | 1 |
| LXC | MD-LX | 3 | 0 | 0 | 4 | 1 |
| LXD | MD-LX | 3 | 0 | 0 | 4 | 1 |
| MQC | MD-QUAD 3 | 114 | 10 | 6 | 2 | 91 |
| CLF | MX-HX | 94 | 1 | 0 | 4 | 4 |
| CPA | MD-CROSS | 75 | 1 | 0 | 4 | 1 |
| CPB | MD-CROSS 2 | 76 | 1 | 0 | 4 | 1 |
| CPC | MD-CROSS 2 | 76 | 1 | 0 | 4 | 1 |
| CPE | MD-CROSS 2 | 76 | 1 | 0 | 4 | 1 |
| MDA | DMON-4S | 121 | 10 | 6 | 3 | 90 |
| MDB | DMON-4S | 121 | 10 | 6 | 3 | 90 |
| MPA | DMON-16SL | 265 | 20 | 6 | 3 | 318 |
| MPB | DMON-16SL | 265 | 20 | 6 | 3 | 318 |
| OAA | MC-DMON-9S | 185 | 15 | 6 | 2 | 185 |
| OBA | MC-DMON-QUAD | 109 | 10 | 6 | 2 | 91 |
| VFA | DMON-6S | 139 | 12 | 6 | 3 | 128 |
| VFB | DMON-6S | 139 | 12 | 6 | 3 | 128 |
| VLA | DMON-12S | 241 | 18 | 6 | 3 | 243 |
| VLB | DMON-12S | 241 | 18 | 6 | 3 | 243 |
| VPA | DMON-16S | 309 | 22 | 6 | 3 | 319 |
| VPB | DMON-16S | 309 | 22 | 6 | 3 | 319 |

Use the per-control entries in the JSON and the bundled SWEEP.md
to record the actual label, baseline, requested value, independent evidence
and exact restoration. Report inconclusive when visibility or behavior differs.
