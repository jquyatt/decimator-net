"""In-memory register backend for offline UCP candidate verification."""

from . import fleet


class FixtureBackend:
    strict_restore = True

    def __init__(self, serial, raw):
        prefix = serial[:3]
        if prefix not in fleet.MODELS or len(raw) != 512 or raw[:2] != b"GW":
            raise ValueError("expected a known prefix and a 512-byte GW register fixture")
        self.serial = serial.encode("ascii")
        self.desc = fleet.MODELS[prefix].encode("ascii")
        self.raw = bytearray(raw)
        self.writes = []
        self.layout = (
            fleet.decimctl.protocol.VFA_Registers if prefix in fleet.MULTIVIEWERS else
            fleet.decimctl.protocol.CPA_HX_V2_Registers if prefix == "CLD" else
            fleet.decimctl.protocol.KPA_Registers if prefix in fleet.KPA_FAMILY else
            fleet.decimctl.protocol.CPA_LX_Registers if prefix.startswith("LX") else
            fleet.decimctl.protocol.CPA_Registers
        )

    def list_devices(self):
        return [(b"Decimator", self.desc, self.serial)]

    def Device(self, *, serial):
        if serial != self.serial.decode("ascii"):
            raise ValueError("fixture serial mismatch")
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    @property
    def registers(self):
        return self.layout.from_buffer_copy(self.raw)

    @property
    def raw_registers(self):
        return bytes(self.raw)

    def fpga_write_bytes(self, address, data):
        if address < 0 or address + len(data) > len(self.raw):
            raise ValueError("fixture write outside register space")
        self.raw[address:address + len(data)] = data
        self.writes.append((address, bytes(data)))
