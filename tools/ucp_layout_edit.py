"""Inspect or edit an offline, decoded UCP SPI layout payload."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from decimator_net.layout import (decode_tally_fields, encode_tally_fields,
                                  decode_layout_fields, decode_geometry, encode_geometry, layout_fields,
                                  window_overlaps, overlay_overlap_flags)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", type=Path, nargs="?", help="raw 128-byte records")
    parser.add_argument("--capacity", type=int, required=True, choices=(4, 6, 9, 12, 16))
    parser.add_argument("--all-fields", action="store_true", help="use all serialized fields")
    parser.add_argument("--geometry", action="store_true", help="inspect or edit window rectangles")
    parser.add_argument("--check-overlap", action="store_true", help="include intersecting window pairs")
    parser.add_argument("--check-overlay-overlap", action="store_true",
                        help="include stock overlay collision flags per window")
    parser.add_argument("--schema", action="store_true", help="print field bit offsets and widths")
    parser.add_argument("--changes", type=Path, help="JSON object keyed by zero-based window index")
    parser.add_argument("--output", type=Path, help="new output file for edited payload")
    args = parser.parse_args()
    if bool(args.changes) != bool(args.output):
        parser.error("--changes and --output must be supplied together")
    if args.check_overlap and not args.geometry:
        parser.error("--check-overlap requires --geometry")
    if args.check_overlay_overlap and not args.geometry:
        parser.error("--check-overlay-overlap requires --geometry")
    if args.all_fields and (args.geometry or args.changes):
        parser.error("--all-fields is read-only and cannot be combined with --geometry")
    if not args.schema and args.payload is None:
        parser.error("a payload is required unless --schema is supplied")
    try:
        if args.schema:
            print(json.dumps(layout_fields(args.capacity), indent=2))
            return
        payload = args.payload.read_bytes()
        if len(payload) % 128 or not 1 <= len(payload)//128 <= args.capacity:
            raise ValueError("record count exceeds model capacity or is invalid")
        if args.geometry:
            if args.changes:
                windows = json.loads(args.changes.read_text())
                payload = encode_geometry(payload, windows)
                with args.output.open("xb") as output:
                    output.write(payload)
            windows = decode_geometry(payload)
            result = {"windows": windows}
            if args.check_overlap:
                result["overlap_pairs"] = window_overlaps(payload)
            if args.check_overlay_overlap:
                result["overlay_overlap_flags"] = overlay_overlap_flags(payload, args.capacity)
            print(json.dumps(result if args.check_overlap or args.check_overlay_overlap else windows, indent=2))
            return
        decode = decode_layout_fields if args.all_fields else decode_tally_fields
        if args.changes:
            changes = {int(k): v for k, v in json.loads(args.changes.read_text()).items()}
            payload = encode_tally_fields(payload, args.capacity, changes)
            with args.output.open("xb") as output:
                output.write(payload)
        print(json.dumps(decode(payload, args.capacity), indent=2))
    except (ValueError, OSError, TypeError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
