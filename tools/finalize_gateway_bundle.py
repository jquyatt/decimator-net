"""Finalize a gateway-only distribution or explicit optional tester bundle.

The independent Companion archive is never built by this utility. It accepts
only the exact locally available artifact when requested.
"""
import argparse
import hashlib
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
COMPANION = "companion-decimator-net-0.2.0-beta.2.tgz"


def finalize(root, companion=None):
    root = Path(root).resolve()
    if not root.is_dir() or (root / ".decimator-net-b78").exists():
        raise ValueError("expected a fresh staged gateway directory")
    wheels = root / "wheelhouse"
    required = {"decimator_net-0.2.0b78-py3-none-any.whl",
                "decimctl-0.4+decimatornet.3-py3-none-any.whl",
                "pylibftdi-0.24.2-py3-none-any.whl"}
    if not required.issubset({p.name for p in wheels.glob("*.whl")}):
        raise ValueError("expected all three exact pinned wheels")
    if any("companion" in p.name.lower() and p.name.lower().endswith((".tgz", ".tar.gz"))
           for p in root.rglob("*")):
        raise ValueError("start with a gateway-only directory; add the optional module explicitly")
    for name in ("start-decimator-net", "start_decimator_net.py", "START-HERE.md"):
        shutil.copyfile(ROOT / "deploy/guided" / name, root / name)
    shutil.copyfile(ROOT / "LICENSE", root / "LICENSE")
    docs = root / "docs"
    docs.mkdir(exist_ok=True)
    for name in ("beta-quickstart.md", "model-support.md", "beta-release-notes.md",
                 "ucp-beta-feedback.md", "ucp-hardware-sweep.md", "ucp-hardware-sweep-v1.json"):
        shutil.copyfile(ROOT / "docs" / name, docs / name)
    model = docs / "model-support.md"
    model.write_text(model.read_text().replace("[HX/LX historical verification](control-coverage.md)",
        "Historical HX/LX verification (see source repository control-coverage.md)").replace(
        "[static ledger](ucp-parity.md)", "[static ledger](../COVERAGE.md)"))
    coverage = (ROOT / "docs/ucp-parity.md").read_text()
    coverage = re.sub(r"\[([^\]]+)\]\((evidence/[^)]+|\.\./(?:tools|tests)/[^)]+)\)",
                      r"\1 (`\2`, source reference)", coverage)
    (root / "COVERAGE.md").write_text(
        "> Technical evidence summary. Source-relative references identify original evidence "
        "locations; the bundle includes selected versioned tables and the full candidate ledger.\n\n" + coverage)
    issue = root / ".github/ISSUE_TEMPLATE"
    issue.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / ".github/ISSUE_TEMPLATE/hardware-beta.yml", issue / "hardware-beta.yml")
    (root / "REPORTING.md").write_text(
        "# Hardware beta reporting\n\nSee [report instructions and privacy guidance](docs/ucp-beta-feedback.md) "
        "and [the detailed sweep](SWEEP.md).\n")
    if companion:
        companion = Path(companion)
        if companion.name != COMPANION or not companion.is_file() or companion.is_symlink():
            raise ValueError(f"expected independent artifact {COMPANION}")
        shutil.copyfile(companion, root / COMPANION)
    title = "Standalone gateway" if companion is None else "Optional tester convenience bundle"
    description = ("The independent Companion module is not included and is not needed for the browser gateway."
                   if companion is None else
                   "This optional bundle contains the exact independently staged Companion archive, alongside the gateway.")
    (root / "README.md").write_text(
        f"# decimator-net 0.2.0b78 — {title}\n\n"
        "Start here: [guided setup](START-HERE.md).\n\n"
        "```sh\nsh start-decimator-net\n```\n\n"
        "The interactive menu offers real devices (default after prompt), demo mode (no USB), or opt-in mapped hardware testing on one authorized serial. "
        "Enter chooses real devices; choose 2 for the hardware-free demo. Non-interactive launches require "
        "explicit --live, --demo or --hardware-beta SERIAL. --check performs preflight without USB or server.\n\n"
        f"{description} Companion 0.2.0-beta.2 is produced in the separate "
        "[canonical module repository](https://github.com/jquyatt/companion-module-decimator-net); its staged "
        f"artifact is `{COMPANION}`. The b78 candidate is staged separately from the published b77 beta.\n\n"
        "- [Install and operator quickstart](docs/beta-quickstart.md)\n"
        "- [Model support and limits](docs/model-support.md)\n"
        "- [Release notes](docs/beta-release-notes.md)\n"
        "- [Hardware report](docs/ucp-beta-feedback.md)\n"
        "- [Technical sweep](SWEEP.md) and [coverage](COVERAGE.md)\n\n"
        "Use only authorized off-air equipment. Mapped hardware writes require the explicit serial-specific hardware beta. "
        "Not affiliated with Decimator Design or Bitfocus.\n")
    if any(p.is_symlink() for p in root.rglob("*")):
        raise ValueError("release directory contains symbolic links")
    files = sorted(p for p in root.rglob("*") if p.is_file() and p != root / "SHA256SUMS")
    (root / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(root).as_posix()}\n" for p in files))
    return len(files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gateway_directory", type=Path)
    parser.add_argument("--companion", type=Path, help="optional exact independent 0.2.0-beta.2 tester artifact")
    args = parser.parse_args()
    print(f"Verified manifest generated for {finalize(args.gateway_directory, args.companion)} staged files.")
