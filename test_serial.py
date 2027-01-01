"""Programmable CRC and stuffing in the model, against published check values."""
import pytest
from asm import assemble
from model import State, step
from serial_unit import Serial, crc_bit
from hostlib import can_bytes, can_request
from test_model import load

def bits(data, msb=False):
    order = range(7, -1, -1) if msb else range(8)
    return [(b >> i) & 1 for b in data for i in order]

@pytest.mark.parametrize("poly,init,xorout,msb,check", [
    (0x4CD1, 0, 0, True, 0x059E),          # CRC-15/CAN
    (0x8C, 0, 0, False, 0xA1),             # CRC-8/MAXIM
    (0x8408, 0xFFFF, 0xFFFF, False, 0x906E),  # CRC-16/X-25
])
def test_published_check_values(poly, init, xorout, msb, check):
    crc = init
    for b in bits(b"123456789", msb):
        crc = crc_bit(crc, b, poly)
    crc ^= xorout
    if msb:                                 # the register is bit-reversed
        crc = int(f"{crc:015b}"[::-1], 2)
    assert crc == check

@pytest.mark.parametrize("ident,data", [
    (0x000, b""), (0x7FF, b"\xff" * 8), (0x123, b"\x00\x00\xff"), (0x555, b"CAN!")])
def test_can_program_matches_reference(ident, data):
    prog, s = load("can_tx.s"), State()
    queue, line, sof = list(can_request(ident, data)), [], None
    for n in range(22000):
        taken, _ = step(prog, s, pins_in=1, tx=queue[0] if queue else None)
        if taken:
            queue.pop(0)
        line.append((s.out >> 8) & 1)
    sof = line.index(0)
    want = bits(can_bytes(ident, data), msb=True)
    assert line[sof:sof + 120 * len(want):120] == want
