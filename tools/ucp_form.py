"""Extract FireMonkey component trees and literal addresses from UCP ARM."""
import argparse
import json
import math
import re
import struct
from pathlib import Path


class Reader:
    def __init__(self, data, pos):
        self.data, self.pos = data, pos

    def take(self, n):
        if n < 0 or self.pos + n > len(self.data):
            raise ValueError(f"invalid length at {self.pos:x}")
        self.pos += n
        return self.data[self.pos-n:self.pos]

    def num(self, n=1):
        return int.from_bytes(self.take(n), 'little')

    def short(self):
        return self.take(self.num()).decode('latin1')

    def props(self):
        props = {}
        while key := self.short():
            props[key] = self.value()
        return props

    def value(self):
        tag = self.num()
        if tag in (0, 8, 9, 13):
            return {0: None, 8: False, 9: True, 13: None}[tag]
        if tag in (2, 3, 4, 19):
            return int.from_bytes(self.take({2:1, 3:2, 4:4, 19:8}[tag]), 'little', signed=True)
        if tag == 5:
            mantissa, exponent = self.num(8), self.num(2)
            return math.ldexp(mantissa * (-1 if exponent >> 15 else 1), (exponent & 32767)-16446)
        if tag in (6, 7):
            return self.short()
        if tag == 10:
            n = self.num(4)
            start = self.pos
            self.take(n)
            return dict(offset=start, length=n)
        if tag == 11:
            return list(iter(self.short, ''))
        if tag in (12, 18, 20):
            return self.take(self.num(4)*(2 if tag == 18 else 1)).decode(
                {12:'latin1', 18:'utf-16le', 20:'utf8'}[tag])
        if tag in (15, 17, 21):
            return struct.unpack('<f' if tag == 15 else '<d', self.take(4 if tag == 15 else 8))[0]
        if tag in (1, 14):
            items = []
            while self.data[self.pos]:
                if tag == 14:
                    if self.num() != 1:
                        raise ValueError(f"collection at {self.pos:x}")
                    items.append(self.props())
                else:
                    items.append(self.value())
            self.num()
            return items
        raise ValueError(f"tag {tag} at {self.pos:x}")

    def component(self):
        obj = dict(offset=self.pos, kind=self.short(), name=self.short(),
                   props=self.props(), children=[])
        while self.data[self.pos]:
            obj['children'].append(self.component())
        self.num()
        return obj


def extract(data):
    import hashlib
    if hashlib.sha256(data).hexdigest() != 'e8f0e1834360defb9ad6702f333d5f9cddbb9aff21627b702222d2025c7ba900':
        raise ValueError("Unknown executable, offsets require a new map")
    form = Reader(data, data.index(b'TPF0\tTMainForm')+4).component()
    nodes = []

    def visit(obj, parent):
        node = {k:v for k,v in obj.items() if k != 'children'}
        node['parent'] = parent
        nodes.append(node)
        for child in obj['children']:
            visit(child, obj['name'])

    visit(form, None)
    strings = []
    for pos in range(0x81e000, 0x839000, 2):
        if data[pos:pos+4] != b'\xb0\x04\x02\x00' or data[pos+4:pos+8] != b'\xff'*4:
            continue
        n = int.from_bytes(data[pos+8:pos+12], 'little')
        if 0 < n < 4096:
            strings.append([pos+12, data[pos+12:pos+12+2*n].decode('utf-16le')])
    return dict(nodes=nodes, strings=strings)


def build_evidence(executable):
    evidence = extract(executable.read_bytes())
    import subprocess
    from ucp_runtime import trace, panel_dispatch, visible_sites
    from ucp_writes import index
    with subprocess.Popen(['otool','-tvV',str(executable)], stdout=subprocess.PIPE,
                          text=True, errors='replace') as process:
        lines = [line for line in process.stdout if line.startswith('00000001006')]
    if process.returncode:
        raise RuntimeError('otool failed')
    evidence['controls'] = trace(lines, evidence['strings'])
    from ucp_coverage import (CONVERTER_GRATICULE_SITES, CONVERTER_PRESET_SITES,
                              CONVERTER_PANEL_SITES, VFA_TALLY_LAYOUT_SITES)
    for row in evidence['controls']:
        pc = row['pc']
        if row['family'] == 'VFA' and pc in VFA_TALLY_LAYOUT_SITES:
            row.update(field=VFA_TALLY_LAYOUT_SITES[pc], layout_writer=0x6a6d10,
                       storage='layout buffer')
        if row['family'] not in ('CPA', 'KPA'):
            continue
        if pc in CONVERTER_GRATICULE_SITES:
            (name, register, mask), call = CONVERTER_GRATICULE_SITES[pc]
            row.update(field=name, register=register, mask=mask, calls=[call])
            if row['kind'] == 'ComboTrackBar':
                row['range'] = [0, 100, 0.5]
        elif pc in CONVERTER_PRESET_SITES:
            preset, calls = CONVERTER_PRESET_SITES[pc]
            row.update(field='graticule-preset', value=preset, calls=list(calls))
        elif pc in CONVERTER_PANEL_SITES:
            (name, register, mask), call = CONVERTER_PANEL_SITES[pc]
            row.update(field=name, register=register, calls=[call])
            if name != 'overlay-text':
                row['mask'] = mask
            if name in ('meter-yellow-start', 'meter-green-start', 'meter-margin'):
                row['range'] = [0, 100, 0.5]
    evidence['writes'] = {int(a,16)-2**32:[r,n] for a,r,n in index(lines)}
    import runpy
    from ucp_expressions import OPERANDS
    variants = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'src/decimator_net/variants.py'))
    expected = variants['dispatch']()
    evidence['variants'] = panel_dispatch(lines, expected)
    for prefix, row in evidence['variants'].items():
        if (row['family'], row['args']) != (expected[prefix]['family'], expected[prefix]['args']):
            raise ValueError(f'Dispatch mismatch {prefix}: {row}')
    binary = executable.read_bytes()
    for i in range(30):
        prefix, model = struct.unpack_from('<QQ', binary, 0xe76208+i*24)
        def literal(address):
            start = address - 2**32
            size = int.from_bytes(binary[start-4:start], 'little')
            return binary[start:start+size*2].decode('utf-16le')
        evidence['variants'][literal(prefix)]['model'] = literal(model)
    for prefix, variant in evidence['variants'].items():
        if variant['family'] == 'VFA':
            variant['formats'] = variants['multiview_formats'](prefix)
            variant['panel_timers'] = prefix in variants['VFA_PANEL_TIMERS']
            variant['test_pattern'] = prefix in variants['VFA_TEST_PATTERN']
            variant['output_3g'] = prefix in variants['VFA_OUTPUT_3G']
            variant['window_flip'] = variants['has_window_flip'](prefix)
            variant['tally_targets'], variant['tally_mask'] = variants['tally_targets'](prefix)
        variant['sites'] = visible_sites(evidence['controls'], variant)
    evidence['expressions'] = OPERANDS
    # Illustrative 1920x1080 four-window layout, generated without bench data.
    evidence["example"] = {"windows": [
        {"x": x, "y": y, "width": 960, "height": 540}
        for y in (0, 540) for x in (0, 960)]}
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('executable', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    evidence = build_evidence(args.executable)
    template = Path(__file__).with_suffix('.html').read_text()
    args.output.write_text(template.replace('/*DATA*/', json.dumps(evidence).replace('<', '\\u003c')))
    print(len(evidence['nodes']), 'components and', len(evidence['strings']), 'strings')


if __name__ == '__main__':
    main()
