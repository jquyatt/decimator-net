"""Verify the pinned decimctl source and apply the PR series in a temporary directory."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


PATCH_DIR = Path(__file__).resolve().parents[1] / "docs/patches"


def verify(checkout, run_tests=False):
    manifest = json.loads((PATCH_DIR / "decimctl-upstream-series-v1.json").read_text())
    with tempfile.TemporaryDirectory(prefix="decimctl-pr-check-") as directory:
        target = Path(directory)
        for entry in manifest["files"]:
            source = checkout / entry["path"]
            data = source.read_bytes()
            blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            executable = bool(source.stat().st_mode & 0o111)
            if blob != entry["sha"] or executable != (entry["mode"] == "100755"):
                raise ValueError(f"Upstream blob or mode differs for {entry['path']}")
            destination = target / entry["path"]
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        for entry in manifest["series"]:
            patch = PATCH_DIR / entry["file"]
            if hashlib.sha256(patch.read_bytes()).hexdigest() != entry["sha256"]:
                raise ValueError(f"Patch digest differs for {patch.name}")
            for args in (("--check",), ()):
                subprocess.run(["git", "apply", *args, str(patch)], cwd=target, check=True)
        if run_tests:
            subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                           cwd=target, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, help="Pristine checkout or extracted pinned tree")
    parser.add_argument("--test", action="store_true", help="Run fixture tests with this Python")
    args = parser.parse_args()
    verify(args.checkout.resolve(), args.test)
    print("Pinned decimctl series verified")
