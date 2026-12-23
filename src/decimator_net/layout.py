"""Offline VFA layout geometry. All indices except window count are zero-based."""

from .layout_records import LAYOUT_FIELDS


def layout_offset(mode, count, slot):
    """Relative SPI byte address from UCP ARM function 0x1006a69bc."""
    if not (0 <= mode < 4 and 1 <= count <= 16 and 0 <= slot < 32):
        raise ValueError("invalid mode, window count or layout slot")
    return (count*(count-1)//2)*0x4000 + (32*mode+slot)*count*128


def decode_geometry(payload):
    if not payload or len(payload) % 128 or len(payload) > 2048:
        raise ValueError("expected one 128-byte record per window")
    windows = []
    for start in range(0, len(payload), 128):
        value = int.from_bytes(payload[start:start+6], "little")
        left, right, top, bottom = [(value >> shift) & 2047 for shift in (0,11,22,33)]
        if right < left or bottom < top:
            raise ValueError("invalid window bounds")
        windows.append(dict(x=left, y=top, width=right-left+1, height=bottom-top+1))
    return windows


def window_overlaps(payload):
    """Return intersecting one-based window pairs, following UCP 0x1006b1488.

    Adjacent windows do not overlap. This checks window rectangles only.
    """
    windows = decode_geometry(payload)
    pairs = []
    for i, a in enumerate(windows):
        for j in range(i + 1, len(windows)):
            b = windows[j]
            if (a["x"] < b["x"] + b["width"] and b["x"] < a["x"] + a["width"]
                    and a["y"] < b["y"] + b["height"] and b["y"] < a["y"] + a["height"]):
                pairs.append([i + 1, j + 1])
    return pairs


def overlay_overlap_flags(payload, model_capacity):
    """Return the stock layout panel's two overlay collision flags per window.

    The native helper tests corners in both directions. Crossing rectangles
    without contained corners do not set a flag.
    """
    records = decode_layout_fields(payload, model_capacity)
    rectangles = []
    for record in records:
        for x_key, y_key, size_key, unit in (
            ("window-1c", "window-20", "window-24", 128),
            ("window-28", "window-2c", "window-30", 112),
        ):
            x, y, size = record[x_key], record[y_key], 1 << record[size_key]
            rectangles.append((x, y, x + unit*size - 1, y + 8*size - 1))

    def corner_inside(a, b):
        return any(b[0] <= x <= b[2] and b[1] <= y <= b[3]
                   for x in (a[0], a[2]) for y in (a[1], a[3]))

    flags = [False] * len(rectangles)
    for i, a in enumerate(rectangles):
        for j in range(i + 1, len(rectangles)):
            b = rectangles[j]
            if corner_inside(a, b) or corner_inside(b, a):
                flags[i] = flags[j] = True
    return [flags[i:i+2] for i in range(0, len(flags), 2)]


def encode_geometry(payload, windows):
    """Replace only the first 44 bits per window, preserving all other fields."""
    if not 1 <= len(windows) <= 16 or len(payload) != len(windows)*128:
        raise ValueError("window count does not match record length")
    result = bytearray(payload)
    for index, window in enumerate(windows):
        x,y,w,h = (window[key] for key in ("x","y","width","height"))
        if not (0 <= x < x+w <= 2048 and 0 <= y < y+h <= 2048):
            raise ValueError("window exceeds 11-bit bounds")
        start = index*128
        packed = x | ((x+w-1)<<11) | (y<<22) | ((y+h-1)<<33)
        packed |= (payload[start+5] & 0xf0) << 40
        result[start:start+6] = packed.to_bytes(6,"little")
    return bytes(result)


def tally_fields(model_capacity):
    """Bit offsets in a UCP 128-byte window record, from ARM 0x1006a6d10."""
    if model_capacity not in (4, 6, 9, 12, 16):
        raise ValueError("unsupported model capacity")
    start = 0x1f3 if model_capacity == 4 else 0x220
    return {"tally-x-offset": (start, 11), "tally-y-offset": (start+11, 11),
            "tally-size-code": (start+22, 6)}


def decode_tally_fields(payload, model_capacity):
    """Decode stored values for each window in a layout payload."""
    if not payload or len(payload) % 128 or len(payload) > 2048:
        raise ValueError("expected one 128-byte record per window")
    fields = tally_fields(model_capacity)
    if len(payload)//128 > model_capacity:
        raise ValueError("window count exceeds model capacity")
    return [{name: (int.from_bytes(payload[i:i+128], "little") >> offset) & ((1 << width)-1)
             for name, (offset, width) in fields.items()}
            for i in range(0, len(payload), 128)]


def encode_tally_fields(payload, model_capacity, changes):
    """Edit stored fields by zero-based window index, preserving every other bit."""
    decode_tally_fields(payload, model_capacity)
    fields = tally_fields(model_capacity)
    result = bytearray(payload)
    for index, updates in changes.items():
        if type(index) is not int or not 0 <= index < len(result)//128:
            raise ValueError("invalid window index")
        start = index*128
        record = int.from_bytes(result[start:start+128], "little")
        for name, value in updates.items():
            if name not in fields:
                raise ValueError("unknown tally field")
            offset, width = fields[name]
            if type(value) is not int or not 0 <= value < 1 << width:
                raise ValueError("tally field exceeds stored width")
            mask = ((1 << width)-1) << offset
            record = (record & ~mask) | (value << offset)
        result[start:start+128] = record.to_bytes(128, "little")
    return bytes(result)


def layout_fields(model_capacity):
    """Return all serialized fields, including fields without confirmed UI names."""
    tally_fields(model_capacity)  # Validate the model capacity.
    return LAYOUT_FIELDS["four" if model_capacity == 4 else "other"].copy()


def decode_layout_fields(payload, model_capacity):
    if not payload or len(payload) % 128 or len(payload) > 2048:
        raise ValueError("expected one 128-byte record per window")
    fields = layout_fields(model_capacity)
    if len(payload)//128 > model_capacity:
        raise ValueError("window count exceeds model capacity")
    return [{name: (int.from_bytes(payload[i:i+128], "little") >> bit) & ((1 << width)-1)
             for name, (bit, width) in fields.items()}
            for i in range(0, len(payload), 128)]


def encode_layout_fields(payload, model_capacity, changes):
    """Update serialized fields by window index while retaining unknown bits."""
    decode_layout_fields(payload, model_capacity)
    fields = layout_fields(model_capacity)
    result = bytearray(payload)
    for index, updates in changes.items():
        if type(index) is not int or not 0 <= index < len(result)//128:
            raise ValueError("invalid window index")
        start = 128*index
        record = int.from_bytes(result[start:start+128], "little")
        for name, value in updates.items():
            if name not in fields:
                raise ValueError("unknown layout field")
            bit, width = fields[name]
            if type(value) is not int or not 0 <= value < 1 << width:
                raise ValueError("layout field exceeds stored width")
            mask = ((1 << width)-1) << bit
            record = (record & ~mask) | (value << bit)
        result[start:start+128] = record.to_bytes(128, "little")
    return bytes(result)
