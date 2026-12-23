"""Local KPA preview selection derived from the stock refresh routine."""

from functools import lru_cache
import json
from pathlib import Path

from . import fleet


@lru_cache(maxsize=1)
def legacy_indices():
    return json.loads(Path(__file__).with_name("kpa_preview_sync.json").read_text())["legacy_index_rows"]


def output_index(code, reference):
    """Translate the native output format selector dispatch at 0x1006da174."""
    if not 0 <= code < 64 or not 0 <= reference < 4:
        raise ValueError("invalid preview format or reference")
    if code < 4:
        return reference + (3 if code & 1 else 0)
    if code < 12:
        return 6
    if code < 25:
        return 7
    if code < 35:
        return 8
    if code < 38:
        return 7
    if code < 41:
        return 8
    if code < 46:
        return 9
    if code < 51:
        return 10
    if code < 54:
        return 9
    if code < 57:
        return 10
    return 0


def synchronized_indices(prefix, raw):
    """Return native requested indices and whether the input index is a sentinel."""
    if prefix not in fleet.KPA_FAMILY or len(raw) != 512:
        raise ValueError("expected a KPA register fixture")
    offset = 0x12 if raw[0x33] & 1 else 0x10
    low, high = raw[offset:offset+2]
    if prefix in fleet.KPA_LEGACY:
        locked = bool(high & 0x10)
        index = legacy_indices()[high & 31][low]
    else:
        locked = bool(high & 0x40)
        _, index = fleet.kpa_native_format(low, high)
    if locked:
        if index in (0, 3):
            index += raw[0x23] & 3
    else:
        # The native refresh writes 0x21 after querying the previous selection.
        # It is a fallback index, not evidence of a detected input format.
        index = 0x21
    return index, output_index(raw[0x22] & 63, raw[0x24] & 3), not locked
