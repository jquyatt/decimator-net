"""Offline SPI NOR command plans for the direct UCP layout programming path.

This module never opens a device. Sector geometry and erase opcode must be
supplied from the device's flash configuration.
"""


def plan_sector_update(address, original, replacement, erase_opcode, sector_size):
    """Plan replacement within complete, aligned sectors, retaining other bytes.

    `address` is the start of `original`. `replacement` has the same length and
    contains the desired complete sector images. Operations are logical SPI
    transactions, with status polling and readback represented explicitly.
    """
    if (sector_size not in (0x1000, 0x10000, 0x40000) or
            (erase_opcode, sector_size) not in ((0xd7, 0x1000), (0xd8, 0x10000), (0xd8, 0x40000))):
        raise ValueError("unsupported UCP erase geometry")
    if (not original or len(original) != len(replacement) or address < 0 or
            address % sector_size or len(original) % sector_size or
            address + len(original) > 0x1000000):
        raise ValueError("expected complete aligned sectors within 24-bit address space")
    operations = []

    def command(data, **details):
        operations.append({"op": "command", "tx": data, **details})

    def wait_ready():
        operations.append({"op": "poll-status", "tx": b"\x05", "busy_mask": 3})

    for offset in range(0, len(original), sector_size):
        old = original[offset:offset+sector_size]
        new = replacement[offset:offset+sector_size]
        if old == new:
            continue
        base = address + offset
        command(b"\x06")
        command(bytes([erase_opcode]) + base.to_bytes(3, "big"))
        wait_ready()
        for page in range(0, sector_size, 256):
            data = new[page:page+256]
            if data == b"\xff" * len(data):
                continue
            command(b"\x06")
            command(b"\x02" + (base+page).to_bytes(3, "big") + data)
            wait_ready()
        operations.append({"op": "verify", "tx": b"\x03" + base.to_bytes(3, "big"),
                           "expected": new})
    return operations
