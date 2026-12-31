"""Turns ideal USB symbols into per-clock samples with jitter and D+/D- skew."""
import math
import random

def waveform(symbols, period, jitter=0.0, skew=0.0, seed=0):
    """period, jitter, skew are in clocks (may be fractional). Each edge moves by
    up to +/-jitter; D- lags D+ by skew (negative: leads). Returns (dp, dm) list."""
    rng = random.Random(seed)
    start = rng.random()                      # random phase against our clock
    edges, moved = [], {}
    for i in range(1, len(symbols)):
        if symbols[i] != symbols[i - 1]:
            edges.append((start + i * period + rng.uniform(-jitter, jitter), i))
    total = math.ceil(len(symbols) * period) + 2
    lines = []
    for lane, delay in ((0, 0.0), (1, skew)):
        value, k, samples = symbols[0][lane], 0, []
        for n in range(total):
            while k < len(edges) and edges[k][0] + delay <= n:
                value = symbols[edges[k][1]][lane]
                k += 1
            samples.append(value)
        lines.append(samples)
    return list(zip(*lines))
