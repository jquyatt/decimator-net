"""Extract pin samples from an explicitly supplied private capture; do not publish them."""
import argparse
from pathlib import Path
import struct
import zlib

from tools.ucp_pcap import bulk_pairs, samples
from decimator_net.capture import decode_spi_transfer

def validated_waveform(pairs, out_id, in_id):
    """Validate explicit operation IDs and framing before extracting pins."""
    out, acknowledgement = pairs[out_id]
    incoming, reply = pairs[in_id]
    for message, kind, operation in ((out, 18, out_id), (acknowledgement, 19, out_id),
                                     (incoming, 18, in_id), (reply, 19, in_id)):
        if (message is None or len(message) < 21 or message[0] != kind
                or int.from_bytes(message[17:21], "little") != operation):
            raise ValueError("unexpected VirtualHere operation ID or message type")
    if len(out) < 46 or len(incoming) < 46 or len(reply) < 37:
        raise ValueError("short VirtualHere message")
    wire, response = out[46:], samples(reply)
    if (out[33], incoming[33]) != (2, 129) or int.from_bytes(out[42:46], "little") != len(wire):
        raise ValueError("unexpected transaction framing")
    if (len(acknowledgement) != 37 or int.from_bytes(acknowledgement[33:37], "little") != len(wire)
            or int.from_bytes(incoming[42:46], "little") != 65535
            or int.from_bytes(reply[33:37], "little") != 8539
            or len(reply) != 37 + 65535 or any(reply[37 + 8539:])):
        raise ValueError("unexpected acknowledgement or padded response framing")
    return wire, response


def fixture(data, out_id, in_id):
    pairs = {key: (request, reply) for key, request, reply in bulk_pairs(data)}
    wire, response = validated_waveform(pairs, out_id, in_id)
    transfer = decode_spi_transfer(wire, response)
    if (transfer["opcode"], transfer["address"], len(transfer["received"])) != (3, 0xa24200, 512):
        raise ValueError("unexpected SPI read")
    # Only the waveform and sampled pins are retained. USB and TCP headers are excluded.
    return zlib.compress(struct.pack("<II", len(wire), len(response)) + wire + response, 9)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--out-id", type=lambda value: int(value, 0), required=True)
    parser.add_argument("--in-id", type=lambda value: int(value, 0), required=True)
    args = parser.parse_args()
    result = fixture(args.capture.read_bytes(), args.out_id, args.in_id)
    with args.output.open("xb") as stream:
        stream.write(result)
