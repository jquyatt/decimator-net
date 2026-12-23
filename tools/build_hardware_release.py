"""Create the optional tester convenience ZIP from a verified standalone gateway."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tarfile

try:
    from .finalize_gateway_bundle import finalize, COMPANION
    from .package_beta import package
except ImportError:  # direct CLI invocation
    from finalize_gateway_bundle import finalize, COMPANION
    from package_beta import package


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(bundle, companion, output):
    bundle, companion, output = map(Path, (bundle, companion, output))
    archive_path = output.parent / (output.name + ".zip")
    if output.exists() or archive_path.exists():
        raise FileExistsError("release directory or archive already exists")
    if companion.name != COMPANION or companion.is_symlink():
        raise ValueError(f"expected independent artifact {COMPANION}")
    with tarfile.open(companion, "r:gz") as archive:
        manifest = json.load(archive.extractfile("decimator-net/companion/manifest.json"))
    if manifest.get("id") != "decimator-net" or manifest.get("version") != "0.2.0-beta.1":
        raise ValueError("unexpected Companion module id/version")
    entries = set()
    for line in (bundle / "SHA256SUMS").read_text().splitlines():
        expected, relative = line.split(maxsplit=1)
        path = Path(relative)
        if (path.is_absolute() or ".." in path.parts or path in entries
                or not (bundle / path).is_file() or any(p.is_symlink()
                    for p in [bundle / path, *(bundle / parent for parent in path.parents)])
                or digest(bundle / path) != expected):
            raise ValueError(f"invalid bundle checksum for {relative}")
        entries.add(path)
    actual = {p.relative_to(bundle) for p in bundle.rglob("*")
              if p.is_file() and p != bundle / "SHA256SUMS"}
    if not entries or entries != actual:
        raise ValueError("standalone manifest must cover the complete payload")
    output.mkdir(parents=True)
    for path in sorted(entries):
        target=output/path
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(bundle/path,target)
    finalize(output, companion)
    return package(output, archive_path)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle",type=Path)
    parser.add_argument("companion",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    print(build(args.bundle,args.companion,args.output))
