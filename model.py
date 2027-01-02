"""Cycle-accurate reference model: one call to step() is one clock."""
from dataclasses import dataclass, field
from isa import decode, CONDS, CFG
from serial_unit import Serial

@dataclass
class State:
    pc: int = 0
    x: int = 0
    osr: int = 0          # output shift register
    isr: int = 0          # input shift register
    out: int = 0x00FF00   # pin output values (uo idles high)
    oe: int = 0x00FF00    # output enables (uio starts released)
    delay: int = 0
    waiting: int = 0      # cycles already spent in WAIT
    sync1: int = 0        # two-flop input synchroniser
    sync2: int = 0
    y: int = 0            # scratch register
    sent: int = 0         # bit last shifted out by out / outod
    ser: Serial = field(default_factory=Serial)

def _put(v, pin, bit):
    return v | (1 << pin) if bit else v & ~(1 << pin)

def step(prog, s, pins_in=0, tx=None, rx_ready=True):
    """Advance one clock. tx: byte offered by host, or None.
    Returns (tx_taken, rx_byte_or_None)."""
    seen = s.sync2
    s.sync2, s.sync1 = s.sync1, pins_in
    s.ser.tick(seen, s)
    if s.delay:
        s.delay -= 1
        return False, None
    i = decode(prog[s.pc])
    nxt, taken, pushed = (s.pc + 1) % len(prog), False, None
    if i.op == "set":
        s.out = _put(s.out, i.pin, i.flag)
    elif i.op == "dir":
        s.oe = _put(s.oe, i.pin, i.flag)
    elif i.op in ("out", "outod"):
        bit = (s.osr >> (7 if i.flag else 0)) & 1
        s.sent = bit
        s.osr = (s.osr << 1) & 0xFF if i.flag else s.osr >> 1
        if i.op == "out":
            s.out = _put(s.out, i.pin, bit)
        else:  # open drain: drive low for 0, release for 1
            s.out = _put(s.out, i.pin, 0)
            s.oe = _put(s.oe, i.pin, not bit)
    elif i.op == "in":
        bit = (seen >> i.pin) & 1
        s.isr = ((s.isr << 1) | bit) & 0xFF if i.flag else (s.isr >> 1) | (bit << 7)
    elif i.op == "waitp":
        if (seen >> i.pin) & 1 != i.flag:
            return False, None
    elif i.op == "pull":
        if tx is None:
            return False, None
        s.osr, taken = tx & 0xFF, True
    elif i.op == "push":
        if not rx_ready:
            return False, None
        pushed = s.isr
    elif i.op == "alu":
        sel, k = i.imm >> 8, i.imm & 0xFF
        if sel == 1:    s.osr = s.isr
        elif sel == 2:  s.isr = s.osr
        elif sel == 3:  s.x = s.isr
        elif sel == 4:  s.osr = k
        elif sel == 5:  s.isr = s.x & 0xFF
        elif sel == 6:  s.isr ^= k
        elif sel == 7:  s.isr &= k
        elif sel == 8:  s.isr = (s.isr + k) & 0xFF
        elif sel == 9:  s.y = s.isr
        elif sel == 10: s.isr ^= s.y
        elif sel == 11: s.isr = (s.isr + s.y) & 0xFF
        elif sel == 12: s.isr = s.y
    elif i.op == "wait":
        if s.waiting < i.imm:
            s.waiting += 1
            return False, None
        s.waiting = 0
    elif i.op == "ldx":
        s.x = i.imm
    elif i.op == "djnz":
        if s.x:
            s.x, nxt = s.x - 1, i.imm
    elif i.op == "jmp":
        nxt = i.imm
    elif i.op == "jpin":
        if (seen >> i.pin) & 1 == i.flag:
            nxt = i.delay
    elif i.op == "jcond":
        value = {"txe": tx is None, "eop": s.ser.eop, "crcok": s.ser.crc_ok(),
                 "isr0": s.isr & 1, "isr1": (s.isr >> 1) & 1,
                 "err": s.ser.error, "zero": s.isr == 0, "lost": s.ser.lost,
                 "clash": bool(s.sent) and not s.ser.line(seen)}.get(CONDS[i.pin] if i.pin < len(CONDS) else None)
        if value is not None and int(value) == i.flag:
            nxt = i.delay
    elif i.op == "cfg":
        s.ser.configure(CFG[i.imm >> 8], i.imm & 0xFF)
    elif i.op == "xfer":
        if not s.ser.xfer(s, i.imm):
            return False, None
    s.pc, s.delay = nxt, 0 if i.op in ("jpin", "jcond") else i.delay
    return taken, pushed
