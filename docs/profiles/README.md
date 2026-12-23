# Observed configuration profiles

> Historical bench device IDs are anonymized aliases. Private network addresses, where shown, are TEST-NET documentation examples. Original records remain private.

`md-hx-post-load-defaults-2026-11-14.json` records the mapped MD-HX settings
read after the visible **Load Defaults** operation in UCP 3.0.6 ARM. It was
generated from the `post_reset` snapshot in
[`../evidence/hx-load-defaults-2026-11-14.json`](../evidence/hx-load-defaults-2026-11-14.json)
using the same profile exporter as the web panel.

This initial 77-step record is bundled with the web panel as **Load observed
defaults into editor** on the MD-HX Setup page. Loading the profile only fills
the JSON editor; the operator must review it and separately apply it. After a
new manual reset and full settings audit, update both the bundled copy and this
record together.

The MD-HX profile applies 77 mapped setting steps through the normal validated
setters. It does not invoke the device's native reset, restore unmapped or
unknown fields, update firmware, or guarantee that every included value is a
factory default. Treat it as a reproducible record of this unit's observed
post-reset mapped state. Review the steps before applying; routing changes can
alter the video signal path.

[`md-lx-post-load-defaults-2026-11-18.json`](md-lx-post-load-defaults-2026-11-18.json)
records the MD-LX output mode observed after the UCP Load Defaults operation on
2026-11-18. Output mode is the only MD-LX setting currently mapped by
decimator-net; the profile therefore records one setting and is not a complete
device reset image. The same profile is bundled in the web package as
`md-lx-observed-defaults.json`.

Regenerating the profile with the current exporter reproduces all 77 saved
steps with no warnings. Compared with the recorded pre-test baseline, four
mapped settings differ:

| Setting | Baseline | After reset |
| --- | --- | --- |
| SDI output source | Scaler | SDI IN |
| HDMI output source | Scaler | SDI IN |
| Scaler source | HDMI IN | SDI IN |
| Overlay target | Scaler | SDI IN |

The baseline predates the deliberate audio meter and UMD changes in the
reset experiment, so this comparison cannot show which of those settings
the reset restored.

A live replay on HX `CLD001` verified all 77 steps against a fresh export,
including the four routing values above. The original configuration was then
reapplied and verified against its own 77-step backup.

For the profile schema and apply behavior, see
[`../config-profile-format.md`](../config-profile-format.md).

## Run a native reset and capture the result

1. In decimator-net Setup, export the current settings to a JSON file you can
   review and reapply afterward.
2. On the MD-HX front panel, select **Setup → Load Defaults** and press
   **Enter**. If using the native USB Control Panel instead, stop decimator-net
   before opening UCP, then quit UCP and restart decimator-net after the reset.
3. Confirm the HX is online and export a second profile. Compare the two
   profiles' `steps` to see which mapped settings changed. Check the video
   output because the reset can change routing.
