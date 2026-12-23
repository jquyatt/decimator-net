"""Generate an offline UCP SPI NOR update plan from complete sector images."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from decimator_net.spi_plan import plan_sector_update


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("replacement", type=Path)
    parser.add_argument("--address", type=lambda s: int(s, 0), required=True)
    parser.add_argument("--erase-opcode", type=lambda s: int(s, 0), required=True)
    parser.add_argument("--sector-size", type=lambda s: int(s, 0), required=True)
    args = parser.parse_args()
    try:
        plan = plan_sector_update(args.address, args.original.read_bytes(), args.replacement.read_bytes(),
                                  args.erase_opcode, args.sector_size)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(plan, indent=2, default=lambda value: value.hex()))


if __name__ == "__main__":
    main()
