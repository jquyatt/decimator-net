"""Inventory explicitly supplied UCP bundles and distribution files offline."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import struct
import zipfile
import zlib


def digest(stream):
    result = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        result.update(block)
    return result.hexdigest()


def architectures(header):
    cpu_names = {7: "x86", 0x1000007: "x86_64", 12: "arm", 0x100000c: "arm64"}
    thin = {b"\xcf\xfa\xed\xfe": "<", b"\xce\xfa\xed\xfe": "<",
            b"\xfe\xed\xfa\xcf": ">", b"\xfe\xed\xfa\xce": ">"}
    fat = {b"\xca\xfe\xba\xbe": (">", 20), b"\xbe\xba\xfe\xca": ("<", 20),
           b"\xca\xfe\xba\xbf": (">", 32), b"\xbf\xba\xfe\xca": ("<", 32)}
    magic = header[:4]
    if magic in thin and len(header) >= 8:
        cpus = [struct.unpack_from(thin[magic] + "I", header, 4)[0]]
    elif magic in fat and len(header) >= 8:
        endian, stride = fat[magic]
        count = struct.unpack_from(endian + "I", header, 4)[0]
        if count > 64 or len(header) < 8 + count * stride:
            raise ValueError("invalid Mach-O architecture table")
        cpus = [struct.unpack_from(endian + "I", header, 8 + i*stride)[0] for i in range(count)]
    else:
        return []
    return [cpu_names.get(cpu, hex(cpu)) for cpu in cpus]


def inspect(path):
    path = Path(path)
    if path.is_dir() and path.suffix.lower() == ".app":
        with (path / "Contents/Info.plist").open("rb") as stream:
            info = plistlib.load(stream)
        executable = path / "Contents/MacOS" / info["CFBundleExecutable"]
        with executable.open("rb") as stream:
            arches = architectures(stream.read(4096))
            stream.seek(0)
            sha = digest(stream)
        return {"path": str(path), "kind": "app", "bundle_version": info.get("CFBundleVersion"),
                "short_version": info.get("CFBundleShortVersionString"),
                "executable": str(executable), "sha256": sha, "architectures": arches}
    if not path.is_file():
        raise ValueError(f"not a bundle or file: {path}")
    with path.open("rb") as stream:
        sha = digest(stream)
    result = {"path": str(path), "kind": path.suffix.lower().lstrip("."),
              "sha256": sha, "size": path.stat().st_size}
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            members = sorted(
                name for name in archive.namelist() if name.endswith(".app/Contents/Info.plist")
            )
            result["bundles"] = []
            for member in members:
                info = plistlib.loads(archive.read(member))
                executable = member.removesuffix("Info.plist") + "MacOS/" + info["CFBundleExecutable"]
                with archive.open(executable) as stream:
                    arches = architectures(stream.read(4096))
                with archive.open(executable) as stream:
                    executable_sha = digest(stream)
                result["bundles"].append({
                    "plist": member, "bundle_version": info.get("CFBundleVersion"),
                    "short_version": info.get("CFBundleShortVersionString"),
                    "executable": executable, "sha256": executable_sha, "architectures": arches,
                })
    elif result["kind"] == "dmg":
        if __package__:
            from .ucp_dmg import bundles
        else:
            from ucp_dmg import bundles
        try:
            result["bundles"] = bundles(path, architectures)
        except (ValueError, KeyError, OSError, struct.error, zlib.error) as exc:
            result["contents"] = f"inspection failed: {exc}"
    else:
        result["contents"] = "not inspected"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps([inspect(path) for path in args.paths], indent=2))


if __name__ == "__main__":
    main()
