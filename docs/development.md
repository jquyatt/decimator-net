# Development

The gateway is a Python 3.10+ package (setuptools ≥77.0.3), using a pinned, patched decimctl driver. The web panel serves static assets with the Python HTTP service. The separately distributed Companion module communicates through HTTP; it does not own USB devices.

## Reproduce a local offline wheelhouse

Use the exact patched driver source corresponding to **0.4+decimatornet.3**, not an unrelated stock decimctl installation. See the [upstream draft](patches/decimctl-model-controls-pr.md) for changes and limitations. The wheelhouse builder requires suitable installed setuptools, pip and pylibftdi 0.24.2; it does not fetch dependencies or vendor UCP.

From the repository root with a build environment that already contains those dependencies:

```sh
python tools/build_beta_bundle.py /path/to/patched-decimctl-source /path/to/new-beta-directory
```

The driver source argument must contain its setup.py, LICENSE, decimctl/ and bin/ directories. The output directory must not exist beforehand. The command constructs the gateway, driver and validated/reconstructed pure-Python pylibftdi wheels, plus evidence tables and sweep/report guidance. A standalone package does not contain Companion; maintain and release the module independently from its canonical [source repository](https://github.com/jquyatt/companion-module-decimator-net). The builder finalizes the gateway-only manifest and launcher. To prepare the optional convenience distribution, copy a fresh staged gateway directory, then run `python tools/finalize_gateway_bundle.py /path/to/fresh-copy --companion /path/to/companion-decimator-net-0.2.0-beta.1.tgz` before archiving. It adds the exact independent tarball and regenerates every hash. The tester bundle is not a second canonical release.

## Tests

With the matched driver installed, from the repository root:

```sh
PYTHONPATH=src python -m unittest discover -s tests
```

Local HTTP tests bind loopback ephemeral ports and need permission to create sockets. Optional native evidence tests may skip when the exact vendor executable is absent; obtain it independently if you have authorization. Do not add vendor applications, installers or raw USB captures to the public source or distribution.

Install and smoke-test new wheels in their own virtual environment. Use the [synthetic fixture](beta-quickstart.md#2-try-it-without-usb) rather than physical USB for routine development. A successful fixture edit is never authorization for a live device write.

Cross-project contract tests can target the built Companion entry point using `UCP_PYTHON` (path to the matched Python interpreter) and `UCP_COMPANION_ENTRY` (path to the extracted module's bundled main.js):

```sh
UCP_PYTHON="$(command -v python)" UCP_COMPANION_ENTRY=/path/to/extracted/module/main.js \
  PYTHONPATH=src node --test tools/companion-*.test.mjs
```

Only run against a known compatible local package. The independently released Companion 0.2.0-beta.1 and gateway 0.2.0b77 agree on the b77 report default; do not assume an older module reports the gateway version automatically.
