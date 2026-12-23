"""Create a synthetic register image for the offline Companion fixture service."""
import argparse
from pathlib import Path

from decimator_net import fleet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new file, never overwritten")
    parser.add_argument("--prefix", choices=sorted(fleet.MODELS), default="MQD")
    args = parser.parse_args()
    # This is deliberately synthetic, with no claimed hardware configuration.
    image = bytearray(512)
    image[:2] = b"GW"
    if args.prefix == "MQD":
        image[0x7c] = 0xa6
    with args.output.open("xb") as output:
        output.write(image)
    print(f"Created synthetic {args.prefix} image at {args.output}")


if __name__ == "__main__":
    main()
