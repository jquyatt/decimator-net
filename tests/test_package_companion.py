import io
import tarfile
import tempfile
import unittest
from pathlib import Path

from tools.package_companion import normalize


class CompanionPackageTests(unittest.TestCase):
    def archive(self, path, name, stamp):
        with tarfile.open(path, "w:gz") as archive:
            entry = tarfile.TarInfo(name)
            entry.mtime = stamp
            entry.uid = stamp
            entry.size = 4
            archive.addfile(entry, io.BytesIO(b"test"))

    def test_reproducible_and_exclusive(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.archive(root / "a.tgz", "decimator-net/main.js", 1)
            self.archive(root / "b.tgz", "decimator-net/main.js", 2)
            normalize(root / "a.tgz", root / "one.tgz")
            normalize(root / "b.tgz", root / "two.tgz")
            self.assertEqual((root / "one.tgz").read_bytes(), (root / "two.tgz").read_bytes())
            with self.assertRaises(FileExistsError):
                normalize(root / "a.tgz", root / "one.tgz")

    def test_rejects_traversal(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.archive(root / "bad.tgz", "decimator-net/../outside", 1)
            with self.assertRaises(ValueError):
                normalize(root / "bad.tgz", root / "out.tgz")
            self.assertFalse((root / "out.tgz").exists())
