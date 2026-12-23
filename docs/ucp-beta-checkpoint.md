# Hardware beta 0.2.0b74 + Companion 0.1.74-beta.1

This is the staged, independently reviewed 0.2.0 prerelease candidate, not stable live UCP parity.

- Combined archive: hardware-beta-b74-companion-b18.zip
- SHA-256: f45a25347f755f8e25b3f270aba867628332ce7d53c94a448310063d5e93e5c8
- Gateway wheel SHA-256: 2c0003eac1ddd9ae4b3c2806653134f1bcfd8a78ef268cb2e21a3cb9827bf9e2
- decimctl 0.4+decimatornet.3 wheel SHA-256: 6bb3d17d4ba978762c56cc806fb278d34e758502ce467a46a1db021cf13682a4
- Companion package SHA-256: cf2b67e54d30c094293fb7b88ad99352d88de616e1552a38d8449aee688fe7f8

Two independent gateway wheelhouse and combined archive builds matched byte-for-byte. All internal SHA256SUMS validated; archive integrity passed.
Public-source run: 260 passed, 16 optional local-artifact checks skipped. Private local UCP evidence run: 275 passed, 1 capture check skipped; the capture check was run separately using local liblz4 and passed (original capture SHA-256 unchanged). All 276 thus passed across the independent runs. Eight combined Companion tests passed, including report-version validation; 2,540 action round trips and 4,496 feedback definitions. Companion source suite: 19 passed, 1 optional integrated fixture test skipped (covered in combined suite). Upstream corrected series and combined patch both passed 67 fixture tests against pinned upstream commit.

No hardware, flash, public release, upstream submission or remote service changes. New generalized controls are fixture-only and hardware effects/firmware gates remain unverified. Serial representations in prior evidence are anonymized; historical bench data and vendor executables/manuals remain out of the release archive.
