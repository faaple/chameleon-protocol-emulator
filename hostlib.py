"""Host-side helpers: CAN frame bits and Ethernet/UDP frames."""
import struct

def can_stuffed(ident, data, remote=None):
    # remote: requested length for a remote frame (data must then be empty)
    """Reference encoder: stuffed bits from SOF to the end of the CRC."""
    def field(v, n):
        return [(v >> i) & 1 for i in range(n - 1, -1, -1)]
    bits = [0] + field(ident, 11) + [int(remote is not None), 0, 0]
    bits += field(len(data) if remote is None else remote, 4)
    for b in data:
        bits += field(b, 8)
    crc = 0
    for b in bits:
        nxt = b ^ (crc >> 14)
        crc = (crc << 1) & 0x7FFF
        if nxt:
            crc ^= 0x4599
    bits += field(crc, 15)
    out, run, last = [], 0, None
    for b in bits:
        out.append(b)
        run, last = (run + 1 if b == last else 1), b
        if run == 5:
            out.append(1 - b)
            run, last = 1, 1 - b
    return out

def can_bytes(ident, data, remote=None):
    """The whole frame with CRC delimiter, ACK and EOF, padded with 1s."""
    out = can_stuffed(ident, data, remote) + [1] * 10
    out += [1] * (-len(out) % 8)
    return bytes(int("".join(map(str, out[i:i + 8])), 2)
                 for i in range(0, len(out), 8))

def can_request(ident, data, remote=None):
    """Bytes to queue for programs/can_tx.s (the chip stuffs and adds the CRC)."""
    length = len(data) if remote is None else remote
    head = (ident << 7 | (remote is not None) << 6 | length) & 0x3FFFF
    return bytes([ident >> 4, (head >> 3) & 255, (head & 7) << 5]) + data

def udp_frame(payload, src_mac=b"\x02\x00\x00\x00\x00\x01",
              src_ip=(192, 168, 50, 2), port=5000):
    """Broadcast UDP frame without preamble or FCS, padded to 60 bytes."""
    udp = struct.pack("!HHHH", port, port, 8 + len(payload), 0) + payload
    head = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(udp), 0, 0, 64, 17, 0,
                       bytes(src_ip), b"\xff" * 4)
    total = sum(struct.unpack("!10H", head))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    head = head[:10] + struct.pack("!H", total ^ 0xFFFF) + head[12:]
    return (b"\xff" * 6 + src_mac + b"\x08\x00" + head + udp).ljust(60, b"\0")

PREAMBLE = b"\x55" * 7 + b"\xd5"
