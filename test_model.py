from pathlib import Path
import pytest
from asm import assemble
from isa import decode, encode
from model import State, step

def load(name):
    return assemble((Path(__file__).parent / "programs" / name).read_text())

def pads(s, ext):
    """Pin levels: driven pins show out, the rest show the outside world."""
    return (s.out & s.oe) | (ext & ~s.oe)

def test_roundtrip():
    for f in ("uart_tx.s", "uart_rx.s", "spi.s", "i2c_probe.s"):
        for w in load(f):
            assert encode(decode(w)) == w

def test_bad_input():
    with pytest.raises(ValueError, match="line 1"):
        assemble("set 3, 1")

@pytest.mark.parametrize("byte", [0x00, 0xA5, 0xFF])
def test_uart_tx(byte):
    prog, s, line, tx = load("uart_tx.s"), State(), [], byte
    for _ in range(6000):
        taken, _ = step(prog, s, tx=tx)
        tx = None if taken else tx
        line.append((s.out >> 8) & 1)
    start = line.index(0)
    bits = [0] + [(byte >> i) & 1 for i in range(8)] + [1]
    assert line[start:start + 5210] == [b for b in bits for _ in range(521)]

@pytest.mark.parametrize("byte", [0x00, 0x5A, 0xFF])
def test_uart_rx(byte):
    prog, s, got = load("uart_rx.s"), State(), []
    bits = [1, 0] + [(byte >> i) & 1 for i in range(8)] + [1, 1]
    for b in bits:
        for _ in range(521):
            _, r = step(prog, s, pins_in=b)
            if r is not None:
                got.append(r)
    assert got == [byte]

def test_spi_full_duplex():
    prog, s, tx, sent, got, sck, n = load("spi.s"), State(), 0xC3, [], [], 0, 0
    reply = [(0x96 >> i) & 1 for i in range(7, -1, -1)]
    for _ in range(200):
        miso = reply[min(n, 7)]
        taken, r = step(prog, s, pins_in=miso, tx=tx)
        tx = None if taken else tx
        new = (s.out >> 9) & 1
        if new and not sck:
            sent.append((s.out >> 8) & 1)
        n += sck and not new
        sck = new
        if r is not None:
            got.append(r)
    assert int("".join(map(str, sent)), 2) == 0xC3 and got == [0x96]

@pytest.mark.parametrize("ack", [0, 1])
def test_i2c_probe(ack):
    prog, s, tx, got, sampled = load("i2c_probe.s"), State(), 0xA0, [], []
    scl = 1
    for _ in range(12000):
        ext = 0xFFFFFF
        if 8 <= len(sampled) <= 9 and not ack:
            ext &= ~(1 << 16)          # fake target pulls SDA low
        pins = pads(s, ext)
        taken, r = step(prog, s, pins_in=pins, tx=tx)
        tx = None if taken else tx
        new = (pads(s, ext) >> 17) & 1
        if new and not scl:
            sampled.append((pads(s, ext) >> 16) & 1)
        scl = new
        if r is not None:
            got.append(r)
    assert int("".join(map(str, sampled[:8])), 2) == 0xA0 and [b & 1 for b in got] == [ack]
