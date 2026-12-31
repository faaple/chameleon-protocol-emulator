"""Model-level receiver stress: jitter, D+/D- skew and clock offset together."""
import pytest
from line_noise import waveform
from model import State, step
from test_model import load
from test_usb import DP, DM, J, PAYLOADS, bits_of, data_packet, encode_packet

NS = 0.06   # clocks per nanosecond at 60 MHz

def receive_ok(period, jitter_ns, skew_ns, ppm, seed):
    prog = [(w & 0xFF00) | period if w >> 8 == 0xE2 else w for w in load("usb_rx.s")]
    bits = data_packet(0x4B, PAYLOADS[seed % len(PAYLOADS)])
    wave = waveform([J] * 5 + encode_packet(bits) + [J] * 10,
                    period * (1 + ppm / 1e6), jitter_ns * NS, skew_ns * NS, seed)
    s, got = State(), []
    for dp, dm in wave:
        _, r = step(prog, s, pins_in=dp << DP | dm << DM)
        if r is not None:
            got.append(r)
    return bits_of(got) == bits and s.ser.status == [1]

# full speed: +/-9 ns per edge is up to 18 ns between edges (spec TJR1: 18.5)
# low speed: the same idea with 75 ns
@pytest.mark.parametrize("period,jitter,skew,ppm", [
    (5, 9, 0, 2500), (5, 0, 16, 2500), (5, 0, -16, 2500), (5, 6, 8, 2500),
    (40, 37, 0, 15000), (40, 0, 80, 15000), (40, 0, -80, 15000), (40, 25, 40, 15000),
])
def test_receiver_margin(period, jitter, skew, ppm):
    failed = [n for n in range(200)
              if not receive_ok(period, jitter, skew, ppm if n % 2 else -ppm, n)]
    assert not failed, f"seeds {failed[:10]}"
