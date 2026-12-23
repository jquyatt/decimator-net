"""Reconstruct the downstream driver from the verified pristine upstream tree."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

PATCH_DIR = Path(__file__).resolve().parents[1] / "docs/patches"

def prepare(checkout, output):
    checkout, output = Path(checkout).resolve(), Path(output).resolve()
    if output.exists():
        raise ValueError("output must be a new directory")
    manifest = json.loads((PATCH_DIR / "decimctl-upstream-series-v1.json").read_text())
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        for entry in manifest["files"]:
            source = checkout / entry["path"]
            data = source.read_bytes()
            blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            if blob != entry["sha"] or bool(source.stat().st_mode & 0o111) != (entry["mode"] == "100755"):
                raise ValueError(f"Upstream blob or mode differs for {entry['path']}")
            target = work / entry["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        for entry in manifest["series"]:
            patch = PATCH_DIR / entry["file"]
            if hashlib.sha256(patch.read_bytes()).hexdigest() != entry["sha256"]:
                raise ValueError(f"Patch digest differs for {patch.name}")
            for args in (("--check",), ()):
                subprocess.run(["git", "apply", *args, str(patch)], cwd=work, check=True)
        setup = (work / "setup.py").read_text()
        old = "version='0.4'"
        if setup.count(old) != 1:
            raise ValueError("unexpected upstream driver version")
        output.mkdir(parents=True)
        for name in ("decimctl", "bin"):
            shutil.copytree(work / name, output / name)
        shutil.copy2(work / "LICENSE", output / "LICENSE")
        (output / "setup.py").write_text(setup.replace(old, "version='0.4+decimatornet.3'"))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, help="pristine pinned upstream checkout or tree")
    parser.add_argument("output", type=Path, help="new source directory")
    args = parser.parse_args()
    prepare(args.checkout, args.output)
