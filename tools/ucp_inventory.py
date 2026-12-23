"""Check local bundle metadata and ZIP central directories for UCP distributions."""
from collections import Counter
import json
import os
from pathlib import Path
import plistlib
import re
import sys
import zipfile

NAME = re.compile(r'(^|/)(ucp[^/]*|.*usb.control.panel.*)\.(app|exe|dmg|pkg|zip)(/|$)', re.I)


def inventory(roots):
    count = Counter()
    matches = []
    errors = []

    def record(exc):
        errors.append([str(exc.filename), type(exc).__name__])

    for root in roots:
        if not root.exists():
            continue
        for directory, _, files in os.walk(root, onerror=record):
            for name in files:
                path = Path(directory) / name
                try:
                    if NAME.fullmatch(name):
                        matches.append(str(path))
                    if name.lower().endswith('.zip'):
                        count['zip'] += 1
                        with zipfile.ZipFile(path) as archive:
                            if any(NAME.search(n) for n in archive.namelist()):
                                matches.append(str(path))
                    elif name == 'Info.plist' and directory.endswith('.app/Contents'):
                        count['app'] += 1
                        with path.open('rb') as stream:
                            info = plistlib.load(stream)
                        if re.search(r'ucp|decimator', str(info.get('CFBundleIdentifier')) +
                                     ' ' + str(info.get('CFBundleExecutable')), re.I):
                            matches.append(str(path))
                except (OSError, ValueError, zipfile.BadZipFile, plistlib.InvalidFileException) as exc:
                    errors.append([str(path), type(exc).__name__])
    return dict(checked=count, matches=sorted(set(matches)), errors=errors)


if __name__ == '__main__':
    print(json.dumps(inventory(map(Path, sys.argv[1:])), indent=2))
