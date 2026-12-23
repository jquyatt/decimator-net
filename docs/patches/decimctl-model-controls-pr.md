# Add converter status snapshots and model-gated MD-HX v2, 12G-CROSS and DMON-QUAD controls

This series brings selected Python device helpers used by decimator-net into decimctl. It does not add the web service or Companion module. It targets quentinmit/decimctl commit `15092e9541ed47e50460c932a7fa1dbd611023f1`, not the downstream fork baseline.

**Suggested review order:**
1. Review the larger prerequisite separately: converter register/status support, MD-HX v2 (CPA) helpers and fixtures. The subsequent patches rely on this baseline.
2. Add allowlisted 12G-CROSS (KPA) and DMON-QUAD (MQD) controls, including corrected KPA packing, model/value checks and readback. Keep the legacy OutputImageAspect enum. Fixture tests check offsets, preservation of adjacent bits and rejected writes.
3. Correct status snapshot firmware display to use register bytes 3 and 5 without removing the existing 16-bit fields.

**Provenance and limits.** The series includes changes carried in the local downstream fork, including its recorded a3a7949 baseline, and behavior compared against UCP 3.0.6. It does not include the UCP executable, firmware or captures. The pinned upstream Apache-2.0 LICENSE and original source headers are retained. No package version bump or claim of upstream acceptance. All verification here is offline and fixture-based. This is not hardware qualification, proof of persistence, or complete UCP parity.

**How to reproduce** (fresh checkout of the exact commit above, clean disposable environment with Python and pylibftdi):
```sh
# Set PATCHDIR to the absolute path of this packet.
for p in decimctl-upstream-prerequisite-v1.patch decimctl-model-controls.patch decimctl-firmware-display.patch; do
  git apply --check "$PATCHDIR/$p" && git apply "$PATCHDIR/$p" || exit 1
done
python -m unittest discover -s tests
```
Expected: 67 tests, OK. Alternatively apply ONLY decimctl-upstream-controls-v1.patch to an untouched pinned checkout and run the same tests. Do not apply both forms. We checked that their resulting file contents and executable bits match.

**Before submission:** verify latest upstream HEAD and rebase/retest if it changed; confirm authorship and permission for local fork contributions; retain Apache notices and document modified files as appropriate; decide whether to submit the prerequisite as a separate PR. Report hardware evidence by model and firmware separately, without treating fake-device results as live readback.

**Release boundaries.** The 0.4+decimatornet.3 gateway wheel corresponds to the recorded three-patch series. The separate, proposed upstream hardening follow-up additionally checks the GW register signature for special DMON setter paths and verifies full bulk-disable readback; it is not included in the b77 wheel. The gateway's generic UCP writes use an offline fixture backend only, and legacy live routes reject DMON prefixes. Do not use the lower-level driver Python setters or raw register CLI as the gateway's guarded beta interface.
