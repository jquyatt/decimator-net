"""Read UCP bundles from standard compressed HFS+ UDIF images without mounting."""

import hashlib
import plistlib
import struct
import zlib


def number(data, offset, fmt):
    return struct.unpack_from(">" + fmt, data, offset)[0]


def bundles(path, architectures):
    with path.open("rb") as stream:
        stream.seek(-512, 2)
        trailer = stream.read(512)
        if trailer[:4] != b"koly":
            raise ValueError("not a UDIF image")
        offset, length = struct.unpack_from(">QQ", trailer, 216)
        if length > 16 * 1024 * 1024:
            raise ValueError("oversized UDIF property list")
        stream.seek(offset)
        resources = plistlib.loads(stream.read(length))["resource-fork"]["blkx"]
        partitions = [r["Data"] for r in resources if "Apple_HFS" in r.get("Name", "")]
        if len(partitions) != 1:
            raise ValueError("expected one HFS+ partition")
        block_map = partitions[0]
        if block_map[:4] != b"mish":
            raise ValueError("invalid UDIF block map")
        size = number(block_map, 16, "Q") * 512
        if size > 512 * 1024 * 1024:
            raise ValueError("oversized HFS+ partition")
        volume = bytearray(size)
        for i in range(number(block_map, 200, "I")):
            kind, _, sector, count, start, compressed = struct.unpack_from(
                ">IIQQQQ", block_map, 204 + 40 * i)
            if kind in (2, 0xffffffff):
                continue
            if (sector + count) * 512 > size:
                raise ValueError("UDIF run exceeds partition")
            stream.seek(number(block_map, 24, "Q") + start)
            data = stream.read(compressed)
            if kind == 0x80000005:
                data = zlib.decompress(data)
            elif kind != 1:
                raise ValueError(f"unsupported UDIF run {kind:#x}")
            if len(data) != count * 512:
                raise ValueError("UDIF run length mismatch")
            volume[sector*512:(sector+count)*512] = data

    if volume[1024:1026] not in (b"H+", b"HX"):
        raise ValueError("unsupported HFS volume")
    block_size = number(volume, 1064, "I")
    if not block_size:
        raise ValueError("invalid HFS block size")

    def fork(record, offset):
        length = number(record, offset, "Q")
        chunks = []
        for i in range(8):
            start, count = struct.unpack_from(">II", record, offset + 16 + 8*i)
            if (start + count) * block_size > len(volume):
                raise ValueError("HFS extent exceeds volume")
            chunks.append(volume[start*block_size:(start+count)*block_size])
        data = b"".join(chunks)
        if len(data) < length:
            raise ValueError("HFS overflow extents are unsupported")
        return data[:length]

    catalog = fork(volume, 1296)
    node_size = number(catalog, 32, "H")
    leaf = number(catalog, 24, "I")
    if node_size < 512:
        raise ValueError("invalid HFS catalog node size")
    directories, files, seen = {}, [], set()
    while leaf:
        if leaf in seen or (leaf+1)*node_size > len(catalog):
            raise ValueError("invalid HFS catalog leaf chain")
        seen.add(leaf)
        node = catalog[leaf*node_size:(leaf+1)*node_size]
        if node[8] != 255:
            raise ValueError("expected HFS catalog leaf")
        for i in range(number(node, 10, "H")):
            offset = number(node, node_size - 2*(i+1), "H")
            key_length = number(node, offset, "H")
            parent = number(node, offset+2, "I")
            chars = number(node, offset+6, "H")
            name = node[offset+8:offset+8+2*chars].decode("utf-16be")
            record = offset + 2 + key_length
            kind = number(node, record, "H")
            if kind == 1:
                directories[number(node, record+8, "I")] = (parent, name)
            elif kind == 2:
                files.append((parent, name, node[record:]))
        leaf = number(node, 0, "I")

    def full_path(parent, name):
        parts, visited = [name], set()
        while parent in directories and parent not in visited:
            visited.add(parent)
            parent, name = directories[parent]
            parts.append(name)
        return "/".join(reversed(parts))

    contents = {full_path(parent, name): record for parent, name, record in files}
    result = []
    for name, record in sorted(contents.items()):
        if not name.endswith(".app/Contents/Info.plist"):
            continue
        info = plistlib.loads(fork(record, 88))
        executable = name.removesuffix("Info.plist") + "MacOS/" + info["CFBundleExecutable"]
        binary = fork(contents[executable], 88)
        data_path = name.removesuffix("Info.plist") + "MacOS/UCP.DAT"
        result.append({"plist": name, "bundle_version": info.get("CFBundleVersion"),
                       "short_version": info.get("CFBundleShortVersionString"),
                       "executable": executable, "sha256": hashlib.sha256(binary).hexdigest(),
                       "architectures": architectures(binary[:4096])})
        if data_path in contents:
            result[-1]["ucp_dat_sha256"] = hashlib.sha256(fork(contents[data_path], 88)).hexdigest()
    return result
