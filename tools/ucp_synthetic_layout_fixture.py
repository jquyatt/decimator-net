"""Create a fabricated 4-window layout fixture for public offline tests."""
import argparse
from pathlib import Path

from decimator_net.layout import encode_geometry, encode_layout_fields


def synthetic_layout():
    boxes = [dict(x=x, y=y, width=960, height=540)
             for y in (0, 540) for x in (0, 960)]
    result = encode_geometry(bytes(512), boxes)
    # Fabricated, valid column baselines. Every byte starts at zero;
    # no data is copied or decoded from a physical device.
    fields = {"window-4c": 48, "window-50": 400, "window-54": 70,
              "window-58": 6, "window-59": 7}
    return encode_layout_fields(result, 4, {i: fields for i in range(4)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("xb") as output:
        output.write(synthetic_layout())
