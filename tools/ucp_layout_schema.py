"""Extract the layout bit fields from Ghidra's 0x1006a6d10 C output."""
import argparse
from pathlib import Path
import re


def extract(source):
    common, branches = source.split("if (param_6", 1)
    four, other = branches.split("\n  else {", 1)

    def calls(text):
        return re.findall(r"FUN_1006a6bf4\(param_1,param_2,param_3,(.*?),\s*"
                          r"(0x[\da-f]+|\d+),\s*(0x[\da-f]+|\d+)\);", text, re.S)

    def field(expression, bit, width):
        expression = re.sub(r"\s+", "", expression)
        special = {"*param_4": "window-left", "*param_4+param_4[2]+-1": "window-right",
                   "param_4[1]": "window-top", "param_4[1]+param_4[3]+-1": "window-bottom",
                   "*(undefined1*)((long)param_4+0x11)": "window-11", "*param_5": "overlay-00"}
        if expression in special:
            name = special[expression]
        else:
            match = re.fullmatch(r"(?:\(char\))?param_4\[(0x[\da-f]+|\d+)\]", expression)
            if match:
                name = f"window-{int(match[1], 0)*4:02x}"
            else:
                match = re.fullmatch(r"\*\(undefined([14])\*\)\(param_([45])\+(0x[\da-f]+|\d+)\)", expression)
                if match:
                    name = f"{'window' if match[2]=='4' else 'overlay'}-{int(match[3], 0):02x}"
                else:
                    match = re.fullmatch(r"param_5\[(0x[\da-f]+|\d+)\]", expression)
                    if not match:
                        raise ValueError(f"unrecognized source expression {expression}")
                    name = f"overlay-{int(match[1], 0):02x}"
        return name, (int(bit, 0), int(width, 0))

    result = {}
    for name, branch, tail in (("four", four, 0x24d), ("other", other, 0x27a)):
        pairs = [field(*call) for call in calls(common) + calls(branch)]
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError(f"duplicate {name} source field")
        fields["window-59"] = (tail, 4)
        occupied = set()
        for bit, width in fields.values():
            bits = set(range(bit, bit+width))
            if occupied & bits or bit+width > 1024:
                raise ValueError(f"overlapping or oversized {name} field at {bit:x}")
            occupied.update(bits)
        result[name] = fields
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    schema = extract(args.source.read_text())
    lines = ['"""UCP ARM layout fields from serializer 0x1006a6d10. Offsets are in bits."""',
             "\nLAYOUT_FIELDS = {"]
    for branch, fields in schema.items():
        lines.append(f"    {branch!r}: {{")
        lines.extend(f"        {name!r}: ({bit:#x}, {width})," for name, (bit, width) in fields.items())
        lines.append("    },")
    lines.append("}\n")
    args.output.write_text("\n".join(lines))


if __name__ == "__main__":
    main()
