"""Normalize a Companion build archive for reproducible local distribution."""

import argparse
import gzip
import io
import tarfile
from pathlib import Path


def normalize(source, destination):
    with tarfile.open(source, "r:gz") as archive:
        entries = {}
        for member in archive.getmembers():
            path = Path(member.name)
            if (path.is_absolute() or ".." in path.parts or not path.parts
                    or path.parts[0] != "decimator-net" or member.name.rstrip("/") in entries
                    or not (member.isdir() or member.isfile())):
                raise ValueError(f"unsupported archive entry {member.name}")
            name = member.name.rstrip("/")
            entries[name] = None if member.isdir() else archive.extractfile(member).read()
    with Path(destination).open("xb") as output:
        with gzip.GzipFile(filename="", mode="wb", fileobj=output, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as archive:
                for name, data in sorted(entries.items()):
                    info = tarfile.TarInfo(name)
                    info.mode = 0o755 if data is None else 0o644
                    info.type = tarfile.DIRTYPE if data is None else tarfile.REGTYPE
                    info.size = 0 if data is None else len(data)
                    archive.addfile(info, None if data is None else io.BytesIO(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("destination")
    args = parser.parse_args()
    normalize(args.source, args.destination)
