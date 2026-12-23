"""Trace literal, tab and event arguments at UCP ARM control factories."""
import re


# Factory -> FireMonkey class from VMT class name pointer at VMT base + 64.
FACTORIES = {0xa748:'Label', 0xa884:'Label', 0xa9c0:'Button', 0xaab4:'Edit',
             0xabc4:'CheckBox', 0xaf84:'SpinBox', 0xacc8:'ComboTrackBar', 0xae20:'ComboTrackBar',
             0xb0dc:'RadioButton', 0xb410:'ComboBox'}


def trace(lines, strings):
    strings = dict(strings)
    rows = []
    tabs = {}
    regs = {}
    stack = {}
    pending = None
    instructions = {}
    for line in lines:
        if not line.startswith('00000001006'):
            continue
        pc = int(line[:16], 16) - 2**32
        instructions[pc] = line[17:].strip()
        family = next((f for lo, hi, f in [(0x696300,0x69c000,'CPA'),
                      (0x6b2000,0x6ba000,'VFA'), (0x6cee00,0x6d6000,'KPA')]
                      if lo <= pc < hi), None)
        if not family:
            continue
        if not rows or family != rows[-1]['family']:
            if regs.get('family') != family:
                regs, stack, pending = {'family':family}, {}, None
        op, *args = re.split(r'[\s,\[\]]+',line[17:].strip().replace(']', ''))
        d = args[0] if args else ''
        def val(key):
            if key in ('wzr','xzr'):
                return 0
            if key.startswith('#'):
                return int(key[1:].rstrip('!'),0)
            return regs.get(key)
        def plus(base, delta):
            if base in ('sp','x29'):
                return (base,delta)
            if isinstance(base,int) and isinstance(delta,int):
                return base+delta
        if op == 'adrp':
            regs[d] = int(args[-1],16)-2**32
        elif op in ('add','sub') and d.startswith('x'):
            n = val(args[2])
            regs[d] = plus(args[1] if args[1] in ('sp','x29') else val(args[1]),
                           -n if op=='sub' and isinstance(n,int) else n)
        elif op == 'mov' and d.startswith(('x','w')):
            regs[d] = val(args[1])
        elif op == 'orr' and args[1]=='wzr':
            regs[d] = val(args[2])
        elif op in ('str','stur','stp') and d.startswith('x'):
            count = 2 if op=='stp' else 1
            base = args[count]
            offset = val(args[count+1]) if len(args)>count+1 else 0
            if base in ('sp','x29') and isinstance(offset,int):
                for j in range(count):
                    stack[base,offset+8*j] = val(args[j])
            if pending is not None and d=='x0' and base.startswith('x') and isinstance(offset,int):
                pending['slot'] = offset
        elif op.startswith('ld') and d.startswith(('x','w')):
            offset = val(args[2]) if len(args)>2 else 0
            regs[d] = stack.get((args[1],offset)) if args[1] in ('sp','x29') else None
            if d=='x1' and op=='ldr' and args[1].startswith('x'):
                regs[d] = ('tab',offset)
            if op=='ldp':
                regs[args[1]]=None
        elif op=='adr' and rows and pc-rows[-1]['pc']<128:
            target=pc+val(args[1])
            if 0x690000 <= target < 0x6f3000:
                rows[-1].setdefault('handler',target)
        elif op in ('bl','blr'):
            target = int(d,16)-0x100680000 if op=='bl' else None
            if target == -0x2510:
                pending={}
            elif pending is not None and op=='blr':
                if 'slot' in pending and val('x1') in strings:
                    tabs[family,pending['slot']]=strings[val('x1')]
                pending=None
            if target == 0xb6a0 and pc == 0x6b7248:
                # Scroll box at member 1988 is parented to tab 108 via X20.
                tabs[family,0x1988] = tabs[family,0x108]
            if target in FACTORIES:
                parent = val('x1')
                tab = tabs.get((family,parent[1])) if isinstance(parent,tuple) else None
                # Nonstandard parent assignments via X9 or a paired stack reload.
                slots = {0x699e6c:0x58, 0x6b39b0:0xa8, 0x6d3620:0x60}
                if pc in slots:
                    tab = tabs[family,slots[pc]]
                row = dict(pc=pc, family=family, kind=FACTORIES[target],
                           tab=tab or 'Unassigned', text='' if target in (0xb410,0xacc8,0xae20) else strings.get(val('x2'),''), options=[])
                if target in (0xb410,0xb0dc):
                    radio=target==0xb0dc
                    ptr=val('x4' if radio else 'x3')
                    last=val('w5' if radio else 'w4')
                    if isinstance(ptr,tuple) and isinstance(last,int) and 0<=last<512:
                        row['options']=[strings.get(stack.get((ptr[0],ptr[1]+j*8)),'')
                                        for j in range(last+1)]
                if target == 0xaf84:
                    row['limits'] = [val('w2'), val('w3'), val('w4')]
                rows.append(row)
            for i in range(19):
                regs.pop('x'+str(i),None)
                regs.pop('w'+str(i),None)
    for row in rows:
        # The loop hoists callback addresses ahead of the controls.
        if row['kind'] == 'Label':
            row.pop('handler', None)
        if 'handler' not in row:
            continue
        start = row['handler']
        for addr in range(start, start + 4096, 4):
            op = instructions.get(addr, '')
            if not op or op == 'ret':
                break
            if op.split() == ['bl','0x10068eec8']:
                row.setdefault('calls', []).append(addr)
    return rows


def panel_dispatch(lines, prefixes):
    """Follow the serial comparison branches, recording W2..4 at each builder call."""
    code = {int(line[:16], 16)-2**32: line.strip().split(None, 2)[1:]
            for line in lines if '00000001006f1e38' <= line[:16] <= '00000001006f2ce0'}
    builders = {'0x10069c2b4': 'CPA', '0x1006bbe84': 'VFA', '0x1006d8ee8': 'KPA'}
    results = {}
    for prefix in prefixes:
        pc = 0x6f1e38
        regs = {}
        equal = False
        for _ in range(len(code)):
            op, args = code[pc]
            if op == 'ldrb':
                dest, base = args.split(', ', 1)
                index = {'[x8, x9]': 0, '[x8]': 0, '[x8, #0x1]': 1, '[x8, #0x2]': 2}[base]
                regs[dest] = ord(prefix[index])
            elif op == 'cmp':
                reg, imm = args.split(', #')
                equal = regs[reg] == int(imm, 0)
            elif op in ('b', 'b.eq', 'b.ne'):
                if op == 'b' or equal == (op == 'b.eq'):
                    pc = int(args, 16)-2**32
                    continue
            elif op in ('mov', 'orr'):
                dest, *_, value = args.split(', ')
                regs[dest] = 0 if value == 'wzr' else int(value[1:], 0)
            elif op == 'bl' and args in builders:
                family = builders[args]
                params = [regs[key] for key in (('w2','w3','w4') if family == 'VFA' else ('w2',))]
                results[prefix] = dict(family=family, args=params, call=pc)
                break
            pc += 4
        else:
            raise ValueError(f"No panel dispatch for {prefix}")
    return results


def visible_sites(controls, variant):
    """Apply confirmed visibility setters, leaving unresolved controls visible."""
    family = variant["family"]
    code = variant["args"][0]
    visible = []
    label = ""
    # CPA jump table 69c374, visibility calls 69b568..69bac4.
    lx = code in range(10, 14)
    cross = code in range(6, 10)
    # KPA jump table 6d8f94, visibility calls 6d687c..6d6b48.
    hx = code in (5, 6, 7)
    for c in controls:
        if c["family"] != family:
            continue
        pc = c["pc"]
        if family == "CPA":
            if lx and c["tab"] in ("Scaling", "Audio"):
                continue
            if not cross and c["tab"] in ("Audio Meters", "Graticules", "Text Overlays"):
                continue
            if 0x696940 <= pc < 0x696b5c or 0x696c64 <= pc < 0x696e58 or 0x696f64 <= pc < 0x697090:
                if lx:
                    continue
            if 0x696e58 <= pc < 0x696f64 or 0x697e54 <= pc < 0x698400:
                if not cross:
                    continue
            if 0x697188 <= pc < 0x697208 and code not in (0, 1, 2, 7, 8, 9):
                continue
            if 0x697208 <= pc < 0x697310 and not lx:
                continue
            if 0x69b0ac <= pc and lx:
                continue
        elif family == "KPA":
            if c["kind"] == "Label":
                label = c["text"]
            if label in ("Genlock Input Status", "HDMI Input Type") and hx:
                continue
            if label == "Use Genlock as Reference" and code not in (0, 1):
                continue
            if label == "Genlock Reference Source":
                continue
            if label == "Apply Overlays to" and not hx:
                continue
        visible.append(pc)
    return visible
