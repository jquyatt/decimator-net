import importlib.util
from pathlib import Path
import plistlib
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib

spec = importlib.util.spec_from_file_location(
    "ucp_manifest", Path(__file__).resolve().parents[1] / "tools/ucp_manifest.py"
)
manifest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(manifest)


class ManifestTests(unittest.TestCase):
    def test_hfs_udif_bundle_identity(self):
        volume = bytearray(32768)
        volume[1024:1026] = b"H+"
        struct.pack_into(">I", volume, 1064, 512)

        def fork(data, offset, start, size):
            struct.pack_into(">Q", data, offset, size)
            struct.pack_into(">II", data, offset+16, start, (size+511)//512)

        fork(volume, 1296, 8, 8192)
        catalog = bytearray(8192)
        struct.pack_into(">H", catalog, 32, 4096)
        struct.pack_into(">I", catalog, 24, 1)
        leaf = memoryview(catalog)[4096:]
        leaf[8] = 255
        entries = [(1, "Volume", 1, 2), (2, "UCP.app", 1, 10),
                   (10, "Contents", 1, 11), (11, "MacOS", 1, 12),
                   (11, "Info.plist", 2, 20), (12, "ucp", 2, 21),
                   (12, "UCP.DAT", 2, 22)]
        payloads = [plistlib.dumps({"CFBundleExecutable": "ucp", "CFBundleVersion": "1"}),
                    b"\xcf\xfa\xed\xfe" + struct.pack("<I", 0x100000c), b"data"]
        for i, payload in enumerate(payloads):
            volume[(24+i)*512:(24+i)*512+len(payload)] = payload
        struct.pack_into(">H", leaf, 10, len(entries))
        offset = 14
        for i, (parent, name, kind, ident) in enumerate(entries):
            encoded = name.encode("utf-16be")
            key_length = 6+len(encoded)
            struct.pack_into(">H", leaf, 4096-2*(i+1), offset)
            struct.pack_into(">HIH", leaf, offset, key_length, parent, len(name))
            leaf[offset+8:offset+8+len(encoded)] = encoded
            record = offset+2+key_length
            struct.pack_into(">H", leaf, record, kind)
            struct.pack_into(">I", leaf, record+8, ident)
            if kind == 2:
                fork(leaf, record+88, 24+ident-20, len(payloads[ident-20]))
            offset = record + (88 if kind == 1 else 248)
        volume[4096:12288] = catalog
        compressed = zlib.compress(volume)
        block_map = bytearray(244)
        block_map[:4] = b"mish"
        struct.pack_into(">Q", block_map, 16, len(volume)//512)
        struct.pack_into(">I", block_map, 200, 1)
        struct.pack_into(">IIQQQQ", block_map, 204, 0x80000005, 0, 0,
                         len(volume)//512, 0, len(compressed))
        xml = plistlib.dumps({"resource-fork": {"blkx": [{"Name": "Apple_HFS", "Data": bytes(block_map)}]}})
        trailer = bytearray(512)
        trailer[:4] = b"koly"
        struct.pack_into(">QQ", trailer, 216, len(compressed), len(xml))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "UCP.dmg"
            path.write_bytes(compressed+xml+trailer)
            sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
            try:
                bundle = manifest.inspect(path)["bundles"][0]
            finally:
                sys.path.pop(0)
            self.assertEqual(bundle["architectures"], ["arm64"])
            self.assertEqual(bundle["bundle_version"], "1")
            self.assertEqual(len(bundle["ucp_dat_sha256"]), 64)

    def test_macho_architectures(self):
        arm = b"\xcf\xfa\xed\xfe" + struct.pack("<I", 0x100000c)
        self.assertEqual(manifest.architectures(arm), ["arm64"])
        fat = b"\xca\xfe\xba\xbe" + struct.pack(">I", 2)
        fat += struct.pack(">IIIII", 0x1000007, 0, 0, 0, 0)
        fat += struct.pack(">IIIII", 0x100000c, 0, 0, 0, 0)
        self.assertEqual(manifest.architectures(fat), ["x86_64", "arm64"])
        with self.assertRaises(ValueError):
            manifest.architectures(fat[:-1])

    def test_zip_bundle_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "UCP.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("UCP.app/Contents/Info.plist", plistlib.dumps({
                    "CFBundleExecutable": "ucp", "CFBundleVersion": "3.0.2"
                }))
                archive.writestr("UCP.app/Contents/MacOS/ucp",
                                 b"\xcf\xfa\xed\xfe" + struct.pack("<I", 0x100000c))
            bundle = manifest.inspect(path)["bundles"][0]
            self.assertEqual(bundle["bundle_version"], "3.0.2")
            self.assertEqual(bundle["architectures"], ["arm64"])
            self.assertEqual(len(bundle["sha256"]), 64)
