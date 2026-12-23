"""Create a deterministic, non-overwriting archive of a local beta bundle."""

import argparse
import hashlib
from pathlib import Path
import zipfile


def package(root, archive):
    root = Path(root).resolve()
    archive = Path(archive).resolve()
    if not root.is_dir() or archive.is_relative_to(root):
        raise ValueError("expected a bundle directory and an archive outside it")
    files = sorted(path for path in root.rglob("*") if path.is_file())
    if not files or any(path.is_symlink() for path in root.rglob("*")):
        raise ValueError("expected a nonempty bundle without symlinks")
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as output:
        for path in files:
            info = zipfile.ZipInfo(str(path.relative_to(root.parent)), (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            output.writestr(info, path.read_bytes())
    return hashlib.sha256(archive.read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(package(args.bundle, args.archive))
