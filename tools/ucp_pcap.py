"""Offline decoder for the bench USER0 IPv4/TCP VirtualHere capture."""
import argparse
import ctypes
from ctypes.util import find_library
import hashlib
import json
from pathlib import Path
import struct

from decimator_net.capture import (
    decode_bulk, decode_fpga_command, decode_fpga_read_samples, decode_spi_transfer,
)
from decimator_net.layout import decode_geometry, layout_offset


def streams(data):
    if data[:4] != bytes.fromhex('d4c3b2a1') or data[20:24] != b'\x93\0\0\0':
        raise ValueError('expected little-endian USER0 PCAP')
    parts = {}
    offset = 24
    while offset < len(data):
        size, original = struct.unpack_from('<II', data, offset+8)
        offset += 16
        if size != original or size < 44 or offset+size > len(data):
            raise ValueError('truncated packet')
        ip = data[offset+4:offset+size]
        offset += size
        if ip[0] >> 4 != 4 or ip[9] != 6:
            raise ValueError('expected one TCP connection')
        tcp = ip[(ip[0] & 15)*4:]
        seq = int.from_bytes(tcp[4:8], 'big')
        payload = tcp[(tcp[12] >> 4)*4:]
        if payload:
            parts.setdefault(ip[12:20]+tcp[:4], []).append((seq,payload))
    if len(parts) != 2:
        raise ValueError('expected two TCP directions')
    for segments in parts.values():
        stream = bytearray()
        first = min(segments)[0]
        for seq, payload in sorted(segments):
            pos = seq-first
            overlap = min(len(stream)-pos, len(payload))
            if overlap < 0 or stream[pos:pos+overlap] != payload[:overlap]:
                raise ValueError('gap or conflicting retransmission')
            stream.extend(payload[overlap:])
        yield stream


def bulk_pairs(data):
    library = find_library('lz4')
    if not library:
        raise RuntimeError('install liblz4 for compressed VirtualHere frames')
    unpack = ctypes.CDLL(library).LZ4_decompress_safe
    unpack.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    unpack.restype = ctypes.c_int
    pairs = {}
    for stream in streams(data):
        i = 0
        while i < len(stream):
            compressed, length = struct.unpack_from('<II',stream,i)
            size = compressed or length
            i += 8
            if not 1 <= length <= 1048576 or size > 1048576 or i+size > len(stream):
                raise ValueError('invalid VirtualHere frame length')
            body = bytes(stream[i:i+size])
            i += size
            if compressed:
                dest = ctypes.create_string_buffer(length)
                if unpack(body,dest,size,length) != length:
                    raise ValueError('invalid LZ4 block')
                body = dest.raw
            if body[0] not in (18,19):
                continue
            if len(body) < (46 if body[0] == 18 else 37):
                raise ValueError('short bulk message')
            key = int.from_bytes(body[17:21], 'little')
            pair = pairs.setdefault(key,{})
            if body[0] in pair:
                raise ValueError('duplicate operation ID')
            pair[body[0]] = body
    for key,pair in sorted(pairs.items()):
        if key == max(pairs) and set(pair) == {18} and pair[18][33] == 129:
            yield key,pair[18],None
            continue
        if set(pair) != {18,19}:
            raise ValueError('unpaired bulk request')
        yield key,pair[18],pair[19]


def samples(reply):
    n = int.from_bytes(reply[33:37],'little')
    if n > len(reply)-37:
        raise ValueError('truncated bulk reply')
    out = bytearray()
    for pos in range(37,37+n,64):
        packet = reply[pos:min(pos+64,37+n)]
        if packet[:2] not in (b'1\x00',b'1\x60'):
            raise ValueError('unexpected FTDI status')
        out.extend(packet[2:])
    return bytes(out)


def pack(samples, mask):
    if len(samples)%8:
        raise ValueError('incomplete byte')
    return bytes(sum(bool(v & mask) << (7-j) for j,v in enumerate(samples[i:i+8]))
                 for i in range(0,len(samples),8))


def decode(data):
    events = []
    pending = None
    read_address = None
    for key,req,res in bulk_pairs(data):
        if res is None:
            events.append(dict(op='trailing-in-request',id=hex(key)))
            continue
        if req[33] == 2:
            wire = req[46:]
            if pending or int.from_bytes(req[42:46],'little') != len(wire):
                raise ValueError('invalid OUT sequence')
            pending = key,req,wire
            continue
        if req[33] != 129:
            raise ValueError('unknown endpoint')
        response = samples(res)
        if not response:
            continue
        if not pending or len(response) != len(pending[2]):
            raise ValueError('unmatched synchronous FTDI transfer')
        out_id,out,wire = pending
        pending = None
        event = dict(out=hex(out_id),response=hex(key))
        if wire.startswith(bytes.fromhex('0040004048484000')):
            command = decode_fpga_command(wire)
            if read_address is not None:
                raise ValueError('unexpected FPGA direction')
            if command['op'] == 'read-command':
                read_address = command['address']
                continue
            event.update(op='write',address=hex(command['address']),value=command['payload'].hex())
        elif wire.startswith(b'\x00@@\x00'):
            if read_address is None or wire != b'\0@@\0'*(len(wire)//4):
                raise ValueError('unexpected read clock')
            payload = decode_fpga_read_samples(response)
            if len(payload)==512 and decode_bulk(out,res)!=payload:
                raise ValueError('register snapshot mismatch')
            event.update(op='read',address=hex(read_address),length=len(payload),
                         sha256=hashlib.sha256(payload).hexdigest(),head=payload[:6].hex())
            read_address = None
        elif len(wire)==8271 and wire[:2]==b'\x84\x80':
            transfer = decode_spi_transfer(wire, response)
            # W24 starts at 0x43 and advances by two per bit at 0x100695ba8.
            payload = transfer['received']
            if (transfer['opcode'], transfer['address']) == (3, 0xa24200):
                if layout_offset(3,4,1)+0xa00000 != transfer['address']:
                    raise ValueError('layout address mismatch')
                event.update(mode_index=3,slot_index=1,windows=decode_geometry(payload))
            event.update(op='spi',opcode=hex(transfer['opcode']),address=f"{transfer['address']:06x}",
                         length=len(payload),sha256=hashlib.sha256(payload).hexdigest())
        elif wire in (b'H',b'\0',b'\0@H',b'\xa4',b'\x84'):
            continue
        else:
            raise ValueError(f'unrecognized transfer {key:x}')
        events.append(event)
    if pending or read_address is not None:
        raise ValueError('incomplete transaction')
    return events


def extract_layout_record(data, address):
    """Extract a uniquely observed SPI read with its paired transaction IDs."""
    matches = []
    pending = None
    for key, request, reply in bulk_pairs(data):
        if reply is None:
            continue
        if request[33] == 2:
            if pending is not None:
                raise ValueError("unmatched OUT transaction")
            wire = request[46:]
            if int.from_bytes(request[42:46], "little") != len(wire):
                raise ValueError("invalid OUT transaction length")
            pending = key, wire
            continue
        if request[33] != 129:
            raise ValueError("unknown endpoint")
        response = samples(reply)
        if not response:
            continue
        if pending is None or len(response) != len(pending[1]):
            raise ValueError("unmatched synchronous FTDI transfer")
        (out_id, wire), pending = pending, None
        if len(wire) != 8271 or wire[:2] != b"\x84\x80":
            continue
        transfer = decode_spi_transfer(wire, response)
        if transfer["opcode"] == 3 and transfer["address"] == address:
            matches.append({"out": out_id, "response": key, "wire_length": len(wire),
                            "response_length": len(response), "payload": transfer["received"]})
    if pending is not None:
        raise ValueError("unmatched OUT transaction")
    if len(matches) != 1:
        raise ValueError(f"expected one matching SPI read, found {len(matches)}")
    return matches[0]


def extract_layout(data, address):
    return extract_layout_record(data, address)["payload"]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pcap',type=Path)
    parser.add_argument("--layout-address", type=lambda s: int(s, 0))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if (args.layout_address is None) != (args.output is None):
        parser.error("--layout-address and --output must be supplied together")
    source = args.pcap.read_bytes()
    if args.output:
        payload = extract_layout(source, args.layout_address)
        with args.output.open("xb") as stream:
            stream.write(payload)
    else:
        print(json.dumps(dict(source=hashlib.sha256(source).hexdigest(),events=decode(source)),indent=2))
