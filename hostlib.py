"""Host-side helpers: CAN frame bits."""

def can_bytes(ident, data):
    """Standard CAN data frame, stuffed, with CRC15, padded with recessive 1s."""
    def field(v, n):
        return [(v >> i) & 1 for i in range(n - 1, -1, -1)]
    bits = [0] + field(ident, 11) + [0, 0, 0] + field(len(data), 4)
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
    out += [1] * 10                      # CRC delimiter, ACK, EOF
    out += [1] * (-len(out) % 8)
    return bytes(int("".join(map(str, out[i:i + 8])), 2)
                 for i in range(0, len(out), 8))
