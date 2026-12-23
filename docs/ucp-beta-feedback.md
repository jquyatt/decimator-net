# Hardware beta feedback

Help validate a model/revision safely by reporting **what was actually observed**, not just what is in the offline catalog. The [model support matrix](model-support.md) describes the boundaries. Use the [per-model hardware sweep](ucp-hardware-sweep.md) on off-air equipment you own or are authorized to test. The offline browser fixture workflow and historical legacy live-control tests are distinct from a new-model physical verification. In b78, use the hardware-beta serial opt-in, record the exact original value, trigger a mapped change, observe output independently, and restore after every test. Stop if readback/restore fails.

## What to include

- Gateway candidate version and wheel SHA-256 (if Companion is involved, also include module version and Companion version in reproduction notes).
- Model prefix (three letters only), hardware revision, firmware, stock UCP version.
- Actual UCP menu/label, requested value, exact baseline, expected result, actual readback and independent evidence (such as output observed on an isolated monitor or separate read-only test).
- Whether restoration was confirmed exact, failed, or not tested. Verify affected and adjacent fields; stop testing if restoration fails.
- Result: pass, fail, inconclusive, or not tested. Include reproduction steps and only redacted supporting evidence.

Never test flash programming, bank restore, firmware, factory reset, or identity/EEPROM writes. Skip unknown, persistent or unavailable controls. A successful local fixture test does **not** qualify as a physical pass: say "offline fixture only" in reproduction/evidence, and report the hardware result as not-tested. If the actual device's visibility/behavior is uncertain, record inconclusive instead of guessing. Report each failure separately.

## Create and validate a JSON report locally

The local CLI supports a machine-readable template and validation. From the wheelhouse parent directory with the matched venv active:

```sh
decimator-net --beta-report-template report.json
shasum -a 256 wheelhouse/decimator_net-0.2.0b78-py3-none-any.whl
# On Linux: sha256sum wheelhouse/decimator_net-0.2.0b78-py3-none-any.whl
```

Use the **actual** wheel filename if another one was installed. Copy the digest printed for the exact tested wheel into `wheel_sha256`; do not invent a hash or use a dependency hash. Open report.json in a local editor. Fill `candidate_version`, `model_prefix`, `hardware_revision`, `firmware`, `ucp_version`, and at least one result. Use `unknown` for unavailable version information (the candidate version and wheel hash must be real). Do not change the schema.

Example **result row** for a fixture-only check, not a confirmed hardware result:

```json
{
  "control": "Meter combination",
  "menu_option": "Bar",
  "baseline": "",
  "requested": "",
  "expected": "",
  "observed": "",
  "independent_evidence": "Offline fixture only; physical output not observed",
  "restore": "not-tested",
  "result": "not-tested",
  "reproduction": "No hardware connected"
}
```

For a physical pass/fail, provide nonempty baseline/requested/expected/observed fields. A pass additionally requires `restore: "exact"` and independent evidence. The validator checks structure and required evidence; it cannot independently validate your device observation.

```sh
decimator-net --beta-report report.json
```

The command prints the validated JSON and never sends it. Existing report templates are never overwritten. Duplicate the row within the existing results array to record each control tested; retain unknown/not-tested entries if relevant.

## Prepare a report in Companion

**Prepare hardware beta report JSON (local)** creates a one-control report in the variable `beta_report_json`. Set the wheel hash, prefix and evidence from the sweep. The selected device's firmware is used if the firmware field is blank. This action doesn't submit anything.

The matched Companion 0.2.0-beta.2 defaults `candidate_version` to b78. Always check the exact gateway version and wheel hash, especially when using an older module. Never silently equate the Companion module's version with the gateway's version.

## Share only reviewed, redacted results

Use the issue form [Hardware beta report](../.github/ISSUE_TEMPLATE/hardware-beta.yml) when the public beta becomes available, or the team's agreed private feedback channel while testing is internal. No publication or submission takes place automatically. Remove:

- Full serial numbers, custom device names and private addresses (only the first three serial characters identify the model prefix).
- API passphrases, credentials, private paths, remote-session identifiers and unrelated desktop content.
- Raw USB/EEPROM/register captures (including unredacted logs) and screenshots that expose identifying data.

Include only cropped/redacted evidence that demonstrates the requested observation. Do not attach vendor UCP binaries or installers.

## Advanced offline fixtures

The [quick start](beta-quickstart.md#2-try-it-without-usb) generates synthetic registers and layout catalogs locally, without any hardware. If a local multiview layout is supplied, each window record is 128 bytes; count must fit the model. Selectors use the supplied JSON keys `[mode, window_count, slot]` where mode and slot are zero-based, and the entry is selected only if all three values exist. They never access SPI or a device bank. Local edits persist only in that running fixture session.

For a KPA-family JSON-only fixture, the preview image can be viewed at `http://127.0.0.1:18766/api/ucp/fixture/preview/KPA001.svg` when launched on port 18766 with that synthetic serial. This preview represents calculated bounds and cropping; it does not verify actual input/output video. Optional EEPROM identity snapshots expose only read-only custom-name feedback and may contain sensitive data; keep private.
