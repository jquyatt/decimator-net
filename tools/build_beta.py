"""Build an offline beta wheel from a clean temporary source copy."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for the wheel and checksum")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        source, wheels = root / "source", root / "wheels"
        source.mkdir()
        for name in ("pyproject.toml", "LICENSE"):
            shutil.copy2(ROOT / name, source / name)
        shutil.copytree(ROOT / "src", source / "src",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info"))
        env = dict(os.environ, SOURCE_DATE_EPOCH="1767225600", PIP_NO_INDEX="1")
        subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-index", "--no-deps",
                        "--no-build-isolation", "--wheel-dir", str(wheels), str(source)],
                       env=env, check=True)
        wheel, = wheels.glob("*.whl")
        digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
        shutil.copy2(wheel, args.output / wheel.name)
        (args.output / "SHA256SUMS").write_text(f"{digest}  {wheel.name}\n")
        print(f"{digest}  {wheel.name}")


if __name__ == "__main__":
    main()
