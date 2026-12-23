"""Extract the two VFA 128-byte packing paths from otool -tvV output."""
import csv
import re
import sys


def fields(lines):
    code = {int(line[:16], 16)-2**32: line[17:].strip() for line in lines
            if '00000001006a6d10' <= line[:16] < '00000001006a7d80'}
    for layout in ('four', 'other'):
        pc = 0x6a6d10
        args = {}
        base = 'window'
        source = None
        while pc < 0x6a7d80:
            op = code[pc]
            if op == 'b.eq\t0x1006a7650' and layout == 'four':
                pc = 0x6a7650
                continue
            if op == 'b\t0x1006a7d78':
                pc = 0x6a7d78
                continue
            match = re.fullmatch(r'(?:orr|mov)\s+w([45]), (?:wzr, )?(wzr|#0x\w+)',op)
            if match:
                args[match[1]] = 0 if match[2]=='wzr' else int(match[2][1:],16)
            if op.startswith('ldr\tx8, [sp, #0x'):
                base = {'0x10':'window','0x8':'derived'}.get(op.split('#')[1][:-1],base)
            load = re.fullmatch(r'ldr[bhs]?\s+w3, \[x8(?:, #(0x\w+))?\]',op)
            if load:
                source = base+'+'+(load[1] or '0x0')
            if op == 'bl\t0x1006a6bf4':
                start, width = args['4'], args['5']
                name = {0:'left',11:'right inclusive',22:'top',33:'bottom inclusive',
                        44:'border X code',46:'border Y code'}.get(start,'')
                yield layout, hex(pc+2**32), start, width, source or 'computed', name
                args, source = {}, None
            pc += 4


if __name__ == '__main__':
    writer = csv.writer(sys.stdout,lineterminator='\n')
    writer.writerow(['capacity','call_va','bit_offset','width','source_candidate','meaning_candidate'])
    writer.writerows(fields(sys.stdin))
