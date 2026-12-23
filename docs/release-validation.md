# b77 release verification plan

CI plan only; no publish/deploy workflow is installed.

## Release candidate checks

- Source: clean public-base commit, staged release branch only, no private unpublished commits, no raw capture or vendor executable introduced.
- Gateway: Python unit suite with exact .3 dependency; fixture-only HTTP web API, direct write-route rejection, error classifier, installer menu and integrity tests.
- Artifacts: verify archive integrity and every SHA256SUMS line, wheel RECORD entries and dependency versions; compare runtime source bytes to wheel; compare independent Companion exact package with official rebuild.
- Companion: source compilation/tests, exact b77 cross-project fixture test, isolated real 5.1.3 import and synthetic status/variables.
- Installer: fresh disposable extraction, actual interactive menu and no-mode noninteractive refusal, live loader-only --check (no USB enumeration); actual synthetic demo, restart/cancel, mismatch/tamper/port failure.

## Future CI (after dependency availability)

Use a GitHub Actions matrix on macOS and Linux (Python 3.10, 3.11, 3.14 or newer compatible versions). Pin exact release artifacts by digest, install wheelhouse without network, run offline unit/fixture/CLI tests and browser smoke; no native USB devices or secrets required for default demo. Add native-library loader checks as a separate non-device job where available. Run the Companion module CI independently using its lockfile and official module builder. Hardware validation is separate, manual, revision-specific and off-air. Until the matched dependency wheel is available through a published release/fork artifact, avoid adding an automatic CI workflow that assumes a PyPI release of the private build.

Do not use raw proprietary UCP binaries or internal capture artifacts in public CI. Optional native evidence tests may skip unless the tester supplies authorized local files. No deployment/publish workflow should execute automatically from a beta test run.
