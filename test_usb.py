import random
import pytest
from model import State, step
from serial_unit import crc_bit
from test_model import load

DP, DM = 16, 17
J, K, SE0 = (0, 1), (1, 0), (0, 0)

def bits_of(data):
    return [(b >> i) & 1 for b in data for i in range(8)]

def crc(data_bits, width, poly):
    c = (1 << width) - 1
    for b in data_bits:
        c = crc_bit(c, b, poly)
    return c ^ ((1 << width) - 1)

def test_crc_published_check_values():
    msg = bits_of(b"123456789")
    assert crc(msg, 16, 0xA001) == 0xB4C8      # CRC-16/USB
    assert crc(msg, 5, 0x14) == 0x19           # CRC-5/USB

def encode_packet(bits):
    """Independent reference transmitter: line state per bit."""
    line, level, ones = [], J, 0
    for b in bits_of([0x80]) + bits:
        for bit in [b] + ([0] if b and ones == 5 else []):
            if not bit:
                level = K if level == J else J
            line.append(level)
            ones = ones + 1 if bit else 0
    return line + [SE0, SE0, J]

def data_packet(pid, payload):
    c = crc(bits_of(payload), 16, 0xA001)
    return bits_of([pid, *payload, c & 255, c >> 8])

PAYLOADS = [b"", b"\x00" * 8, b"\xff" * 8, b"\x01\x02\x03"] + [
    random.Random(n).randbytes(8) for n in range(20)]

@pytest.mark.parametrize("payload", PAYLOADS)
def test_transmit(payload):
    prog, s, queue, line = load("usb_tx.s"), State(), [0x80, 0xC3, *payload], []
    for _ in range(8000):
        taken, _ = step(prog, s, tx=queue[0] if queue else None)
        if taken:
            queue.pop(0)
        line.append(((s.out >> DP) & 1, (s.out >> DM) & 1) if (s.oe >> DP) & 1 else None)
    want = encode_packet(data_packet(0xC3, payload))
    start = next(n for n, v in enumerate(line) if v is not None)
    assert line[start:start + 40 * len(want)] == [v for v in want for _ in range(40)]
    assert line[start + 40 * len(want)] is None and not s.ser.underrun

def receive(symbols, period):
    prog, s, got, t = load("usb_rx.s"), State(), [], 0
    line = [J] * 5 + symbols + [J] * 10
    for n in range(int(len(line) * period)):
        dp, dm = line[int(n / period)]
        _, r = step(prog, s, pins_in=dp << DP | dm << DM)
        if r is not None:
            got.append(r)
    return got, s.ser.status

@pytest.mark.parametrize("period", [39.4, 40.0, 40.6])   # +/-1.5 %
@pytest.mark.parametrize("payload", PAYLOADS)
def test_receive_data(payload, period):
    bits = data_packet(0x4B, payload)
    got, status = receive(encode_packet(bits), period)
    assert bits_of(got) == bits and status == [1]

def test_receive_token_and_handshake():
    field = bits_of([0x15, 0x07])[:11]
    c = crc(field, 5, 0x14)
    token = bits_of([0x69]) + field + [(c >> i) & 1 for i in range(5)]
    got, status = receive(encode_packet(token), 40)
    assert bits_of(got) == token and status == [1]
    assert receive(encode_packet(bits_of([0xD2])), 40) == ([0xD2], [1])

def test_receive_rejects_corruption():
    bits = data_packet(0xC3, b"hello")
    bits[20] ^= 1
    assert receive(encode_packet(bits), 40)[1] == [2]
