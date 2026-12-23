"""Index direct ARM64 calls to the 3.0.6 FPGA writer from otool -tvV output."""
import csv
import re
import sys
from collections import deque

# Restrict immediate inference to the last three instructions before the call.
def immediate(line, reg):
    if line == f"mov\tw{reg}, wzr":
        return "0x0"
    match = re.fullmatch(r'(?:mov\s+|orr\s+)w' + reg + r', (?:wzr, )?#(0x[0-9a-f]+)', line)
    return match[1] if match else ''


def index(lines):
    previous = deque(maxlen=3)
    for line in lines:
        if not re.match(r'^[0-9a-f]{16}\s', line):
            continue
        address, op = line.strip().split(None, 1)
        if op.split() == ['bl', '0x10068eec8'] and len(previous) >= 2:
            def argument(reg):
                for line in reversed(previous):
                    if line.startswith(('bl','b.','ret')):
                        break
                    if re.match(r'\w+\s+[wx]' + reg + ',', line):
                        return immediate(line,reg)
                return ''
            yield hex(int(address, 16)), argument('3'), argument('4')
        previous.append(op)


if __name__ == '__main__':
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['call_va', 'register_candidate', 'length_candidate'])
    writer.writerows(index(sys.stdin))
