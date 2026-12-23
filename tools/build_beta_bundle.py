"""Build a local beta wheelhouse using a supplied decimctl source and installed pylibftdi."""

import argparse
import base64
import csv
import hashlib
import importlib.metadata
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def installed_pylibftdi(output):
    dist = importlib.metadata.distribution("pylibftdi")
    if dist.version != "0.24.2" or "Tag: py3-none-any" not in (dist.read_text("WHEEL") or ""):
        raise ValueError("expected installed pure-Python pylibftdi 0.24.2")
    info = f"pylibftdi-{dist.version}.dist-info"
    files = {}
    for entry in dist.files or ():
        name = str(entry)
        if not (name.startswith("pylibftdi/") or name.startswith(info + "/")):
            continue
        if "__pycache__" in name or name.endswith((".pyc", "/RECORD", "/INSTALLER", "/REQUESTED", "/direct_url.json")):
            continue
        data = Path(dist.locate_file(entry)).read_bytes()
        if entry.hash:
            digest = base64.urlsafe_b64encode(hashlib.new(entry.hash.mode, data).digest()).rstrip(b"=").decode()
            if digest != entry.hash.value:
                raise ValueError(f"installed file hash mismatch: {name}")
        files[name] = data
    if f"{info}/WHEEL" not in files or f"{info}/METADATA" not in files:
        raise ValueError("incomplete installed pylibftdi metadata")
    record = io.StringIO(newline="")
    writer = csv.writer(record, lineterminator="\n")
    for name, data in sorted(files.items()):
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        writer.writerow((name, "sha256=" + digest, len(data)))
    writer.writerow((info + "/RECORD", "", ""))
    files[info + "/RECORD"] = record.getvalue().encode()
    wheel = output / f"pylibftdi-{dist.version}-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            item = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = 0o644 << 16
            archive.writestr(item, data)


def write_sweep(output):
    ledger = json.loads((ROOT / "docs/evidence/ucp306-parity-v1.json").read_text())
    lines = [
        "# Hardware beta sweep",
        "",
        "Use one authorized, off-air device per prefix and hardware revision.",
        "Record firmware, UCP version and the candidate wheel SHA-256.",
        "For each control, confirm the stock label and menu before testing.",
        "Record the baseline, make one reversible change in stock UCP, obtain independent",
        "readback or visual proof, then restore and verify the exact baseline.",
        "Skip unknown, destructive, persistent or unavailable controls. Stop if restore fails.",
        "Skip bulk meter actions when the baseline is mixed or unmapped.",
        "For bulk actions, verify the entire affected buffer and the untouched side.",
        "Do not program flash or restore a whole layout bank.",
        "The entries below are offline candidates and require model and firmware confirmation.",
        "Use the local report command for pass, fail, inconclusive and not-tested results.",
    ]
    for prefix, model in ledger["models"].items():
        counts = model["counts"]
        lines.extend(["", f"## {prefix} · {model['model']}", "",
                      f"Interactive sites {counts['interactive_sites']}, static-only "
                      f"{counts['static_only_sites']}, unknown {counts['unknown_sites']}, "
                      f"hardware samples {counts['hardware_verified_sites']}.",
                      "", "| Candidate control | UCP label | Result |", "|---|---|---|"])
        seen = set()
        for site in model["sites"]:
            name = site.get("control")
            field = site.get("field") or {}
            if site["site"] in ("0x1006b5a88", "0x1006b5ae4", "0x1006b5bbc"):
                lines.append(f"| {name} | {site['label']} (local preview) | not-tested |")
                continue
            if site["site"] in ("0x1006b4790", "0x1006b4804", "0x1006b4878",
                                "0x1006b48ec", "0x1006b4960", "0x1006b49d4"):
                # Layout controls exist only when a local layout fixture is loaded.
                for item in field.get("instances", []):
                    key = item["name"].split("-layout-", 1)[1]
                    candidate = f"layout-window-{item['row']}-{key}"
                    lines.append(f"| {candidate} | {key} (local layout fixture) | not-tested |")
                continue
            if field.get("trace") in ("ucp306-overlay-position-check-v1.json",
                                      "ucp306-layout-size-headers-v1.json", "ucp306-meter-span-v1.json"):
                for item in field.get("instances", []):
                    lines.append(f"| {item['name']} | {site['label']} (staged layout) | not-tested |")
                continue
            if field.get("scope") == "local staged layout" and field.get("stored_field") in (
                    "window-10", "window-11"):
                for item in field["instances"]:
                    lines.append(f"| {item['name']} | {site['label']} (staged) | not-tested |")
                continue
            if not name or site["offline_edit_disabled"] or name in seen:
                continue
            seen.add(name)
            label = (site.get("label") or "Unresolved").replace("|", "\\|")
            lines.append(f"| {name} | {label} | not-tested |")
            for item in field.get("instances", []):
                other = item.get("name") if isinstance(item, dict) else None
                if not other or other in seen:
                    continue
                seen.add(other)
                lines.append(f"| {other} | {label} (instance) | not-tested |")
    lines[2:2] = ["See SWEEP-v1.json for read-only, disabled and conditional controls.",
                  "Its candidate dispositions require independent model and firmware confirmation."]
    (output / "SWEEP.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if __package__:
        from .build_ucp_sweep import build
    else:
        from build_ucp_sweep import build
    (output / "SWEEP-v1.json").write_text(
        json.dumps(build(ledger), indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decimctl_source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    wheels = args.output / "wheelhouse"
    wheels.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "decimctl"
        source.mkdir()
        for name in ("setup.py", "LICENSE"):
            shutil.copy2(args.decimctl_source / name, source / name)
        for name in ("decimctl", "bin"):
            shutil.copytree(args.decimctl_source / name, source / name,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        env = dict(os.environ, SOURCE_DATE_EPOCH="1767225600", PIP_NO_INDEX="1")
        project = Path(tmp) / "decimator-net"
        project.mkdir()
        for name in ("pyproject.toml", "LICENSE"):
            shutil.copy2(ROOT / name, project / name)
        shutil.copytree(ROOT / "src", project / "src",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info"))
        for package in (source, project):
            subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-index", "--no-deps",
                            "--no-build-isolation", "--wheel-dir", str(wheels.resolve()), str(package)],
                           check=True, env=env)
    if not list(wheels.glob("decimctl-0.4+decimatornet.3-*.whl")):
        raise ValueError("decimctl source must build version 0.4+decimatornet.3")
    installed_pylibftdi(wheels)
    write_sweep(args.output)
    for source, destination in (
        ("docs/evidence/ucp306-parity-v1.json", "UCP-COVERAGE-v1.json"),
        ("docs/evidence/ucp306-tally-targets-v1.json", "TALLY-TARGETS-v1.json"),
        ("docs/evidence/ucp306-identity-reader-v1.json", "IDENTITY-READER-v1.json"),
        ("docs/evidence/ucp306-tally-coordinates-v1.json", "TALLY-COORDINATES-v1.json"),
        ("docs/evidence/ucp306-tally-refresh-v1.json", "TALLY-REFRESH-v1.json"),
        ("docs/evidence/ucp306-tally-native-branch-v1.json", "TALLY-NATIVE-BRANCH-v1.json"),
        ("docs/evidence/ucp306-vfa-hdmi-output-trace-v1.json", "VFA-HDMI-OUTPUT-v1.json"),
        ("docs/evidence/ucp306-vfa-layout-aspects-v1.json", "VFA-LAYOUT-ASPECTS-v1.json"),
        ("docs/evidence/ucp306-vfa-layout-menu-v1.json", "VFA-LAYOUT-MENU-v1.json"),
        ("docs/evidence/ucp306-vfa-window-geometry-v1.json", "VFA-WINDOW-GEOMETRY-v1.json"),
        ("docs/evidence/ucp306-layout-columns-check-v1.json", "LAYOUT-COLUMNS-CHECK-v1.json"),
        ("docs/evidence/ucp306-kpa-colour-handlers-v1.json", "KPA-COLOUR-HANDLERS-v1.json"),
        ("docs/evidence/ucp306-layout-selectors-unlabeled-v1.json", "LAYOUT-SELECTORS-UNLABELED-v1.json"),
        ("docs/evidence/ucp306-layout-overlay-overlap-check-v1.json", "LAYOUT-OVERLAY-OVERLAP-CHECK-v1.json"),
        ("docs/evidence/ucp306-vfa-status-v1.json", "VFA-STATUS-v1.json"),
        ("docs/evidence/ucp306-vfa-graticule-bulk-check-v1.json", "VFA-GRATICULE-BULK-CHECK-v1.json"),
        ("src/decimator_net/vfa_formats.json", "VFA-FORMATS-v1.json"),
        ("src/decimator_net/kpa_legacy_formats.json", "KPA-LEGACY-FORMATS-v1.json"),
        ("docs/evidence/ucp306-converter-status-v1.json", "CONVERTER-STATUS-v1.json"),
        ("docs/evidence/ucp306-vfa-transmit-v1.json", "VFA-TRANSMIT-v1.json"),
        ("docs/evidence/ucp306-vfa-meter-buffer-v1.json", "VFA-METER-BUFFER-v1.json"),
        ("docs/evidence/ucp306-vfa-meter-refresh-v1.json", "VFA-METER-REFRESH-v1.json"),
        ("docs/evidence/ucp306-tally-menu-gates-v1.json", "TALLY-MENU-GATES-v1.json"),
        ("docs/evidence/ucp306-layout-size-headers-v1.json", "LAYOUT-SIZE-HEADERS-v1.json"),
        ("docs/evidence/ucp306-overlay-position-check-v1.json", "OVERLAY-POSITION-CHECK-v1.json"),
        ("docs/evidence/ucp306-meter-span-v1.json", "METER-SPAN-v1.json"),
        ("docs/evidence/ucp306-auto-save-v1.json", "AUTO-SAVE-v1.json"),
        ("docs/evidence/ucp306-converter-menus-v1.json", "CONVERTER-MENUS-v1.json"),
        ("docs/evidence/ucp306-converter-format-write-v1.json", "CONVERTER-FORMAT-WRITE-v1.json"),
        ("docs/evidence/ucp306-test-patterns-v1.json", "TEST-PATTERNS-v1.json"),
        ("docs/evidence/ucp306-test-audio-v1.json", "TEST-AUDIO-v1.json"),
        ("docs/evidence/ucp306-audio-routing-v1.json", "AUDIO-ROUTING-v1.json"),
        ("docs/evidence/ucp306-converter-text-v1.json", "CONVERTER-TEXT-v1.json"),
        ("docs/evidence/ucp306-converter-graticule-v1.json", "CONVERTER-GRATICULE-v1.json"),
        ("docs/evidence/ucp306-kpa-preview-v1.json", "KPA-PREVIEW-v1.json"),
        ("src/decimator_net/kpa_preview_sync.json", "KPA-PREVIEW-SYNC-v1.json"),
        ("docs/evidence/ucp306-kpa-preview-sync-check-v1.json", "KPA-PREVIEW-SYNC-CHECK-v1.json"),
        ("docs/evidence/ucp306-kpa-input-geometry-check-v1.json", "KPA-INPUT-GEOMETRY-CHECK-v1.json"),
        ("docs/evidence/ucp306-kpa-rectangles-check-v1.json", "KPA-RECTANGLES-CHECK-v1.json"),
        ("docs/ucp-parity.md", "COVERAGE.md"),
    ):
        shutil.copyfile(ROOT / source, args.output / destination)
    # Build the canonical gateway-only bundle. The separate Companion
    # repository owns its independently versioned module archive.
    from finalize_gateway_bundle import finalize
    finalize(args.output)


if __name__ == "__main__":
    main()
