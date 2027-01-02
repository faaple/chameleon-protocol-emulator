"""Line-coding hardware for cfg/xfer: NRZI, bit stuffing, CRC, clock recovery.

D+ is the 'pins' setting, D- is the next pin. Low-speed USB: J = (0,1).
"""
CRCS = {0: None, 1: (5, 0x14, 0x06), 2: (16, 0xA001, 0xB001),
        3: (32, 0xEDB88320, 0xDEBB20E3)}  # width, poly, residue

CFG_CUSTOM = 4                       # "cfg crc 4" selects the programmed CRC

def crc_bit(crc, bit, poly):
    return (crc >> 1) ^ poly if (crc ^ bit) & 1 else crc >> 1

class Serial:
    def __init__(self):
        self.base, self.period, self.nrzi, self.stuff = 16, 40, True, True
        self.kind, self.crc, self.status = 0, 0, []
        self.manch, self.mid, self.mid_bit = False, False, 0
        # transmit
        self.timer, self.late, self.sending, self.underrun = 0, 0, False, False
        self.level, self.n, self.tail = 0, 0, 0
        self.run, self.last, self.rx_run, self.rx_last = 0, 0, 0, 0
        self.stuff_len, self.stuff_both = 6, False
        self.user_poly, self.user_residue, self.format = 0, 0, 0
        self.watch, self.arb, self.lost, self.hit = 0, False, False, False
        # receive
        self.rx = "off"           # off, hunt, data
        self.phase, self.prev_line, self.prev_bit = 0, 0, 0
        self.zeros, self.shift, self.count, self.byte = 0, 0, 0, None
        self.eop, self.error = False, False

    def configure(self, reg, val):
        if reg == "mode":
            self.nrzi, self.stuff, self.manch = bool(val & 1), bool(val & 2), bool(val & 4)
        elif reg == "pins":
            self.base = val & 31
        elif reg == "period":
            self.period = val
        elif reg == "crc":
            self.kind = val & 7
            width = self.width()
            ones = self.kind != CFG_CUSTOM or self.format & 64
            self.crc = ((1 << width) - 1) & 0xFFFFFFFF if width and ones else 0
        elif reg.startswith("poly") or reg.startswith("res"):
            name = "user_poly" if reg.startswith("poly") else "user_residue"
            shift = 8 * int(reg[-1])
            old = getattr(self, name) & ~(0xFF << shift)
            setattr(self, name, old | val << shift)
        elif reg == "crcfmt":
            self.format = val
        elif reg == "watch":
            self.watch, self.arb = val & 31, bool(val & 128)
            self.lost, self.hit = False, False
        elif reg == "stuff":
            self.stuff_len, self.stuff_both = val & 15, bool(val & 16)
        else:
            self.status.append(val)

    def width(self):
        if self.kind == CFG_CUSTOM:
            return self.format & 63
        return CRCS[self.kind][0] if self.kind in CRCS and self.kind else 0

    def _poly(self):
        return self.user_poly if self.kind == CFG_CUSTOM else CRCS[self.kind][1]

    def crc_ok(self):
        if not self.kind:
            return False
        want = self.user_residue if self.kind == CFG_CUSTOM else CRCS[self.kind][2]
        return self.crc == want

    def _feed(self, bit):
        if self.kind:
            self.crc = crc_bit(self.crc, bit, self._poly())

    def line(self, pins):
        return (pins >> self.watch) & 1

    def tick(self, pins, s):
        if self.hit:                        # the flag is registered
            self.lost, self.hit = True, False
        if self.timer:
            self.timer -= 1
            quarter = self.period >> 2
            if (self.arb and self.sending and self.last and quarter
                    and self.timer == quarter and not self.line(pins)):
                self.hit, self.sending, self.mid = True, False, False
                self.run, self.n, self.tail = 0, 0, 0
        elif self.sending:
            self.late += 1
        if self.mid and self.timer == self.period - self.period // 2:
            self._pins(s, self.mid_bit, 1 - self.mid_bit)
            self.mid = False
        if self.rx != "off":
            self._receive((pins >> self.base) & 1, (pins >> (self.base + 1)) & 1)

    # ---- transmit ----
    def _drive(self, s, dp, dm):
        self.underrun |= self.late > 0
        self._pins(s, dp, dm)
        self.timer, self.late, self.mid = self.period, 0, False

    def _pins(self, s, dp, dm):
        mask = 3 << self.base
        s.out = (s.out & ~mask) | (dp << self.base) | (dm << (self.base + 1))
        s.oe |= mask

    def _send(self, s, bit):
        if not self.sending:
            self.level, self.run, self.sending, self.late = 0, 0, True, 0
        self.level = self.level ^ (not bit) if self.nrzi else bit
        if self.manch:
            self._drive(s, int(not bit), int(bool(bit)))
            self.mid, self.mid_bit = True, int(bool(bit))
        else:
            self._drive(s, int(self.level), int(not self.level))
        self.run = self._next_run(self.run, self.last, bit)
        self.last = int(bool(bit))

    def _next_run(self, run, last, bit):
        if self.stuff_both:
            return min(run + 1, 15) if run and bit == last else 1
        return min(run + 1, 15) if bit else 0

    def xfer(self, s, imm):
        """Returns True when the instruction has finished."""
        if imm >> 11:
            return self._xfer_rx(s, imm)
        if self.lost:                            # give up: drive nothing
            return True
        if self.timer:
            return False
        if self.stuff and self.run == self.stuff_len:   # stuffed bit first
            self._send(s, 1 - self.last if self.stuff_both else 0)
            return False
        if imm & 64:                             # EOP: SE0, SE0, J, release
            if not self.nrzi and not self.manch:     # NRZ: just end
                self.sending, self.run = False, 0
                return True
            self.tail += 1
            if self.manch:
                self._drive(s, int(self.tail < 4), 0)
                if self.tail < 4:
                    return False
                self.tail, self.sending, self.run = 0, False, 0
                return True
            if self.tail <= 2:
                self._drive(s, 0, 0)
            elif self.tail == 3:
                self._drive(s, 0, 1)
            else:
                s.oe &= ~(3 << self.base)
                self.tail, self.sending, self.run = 0, False, 0
                return True
            return False
        if imm & 32:                             # send the CRC
            width = self.width()
            if not width:
                return True
            inv = self.format >> 7 if self.kind == CFG_CUSTOM else 1
            self._send(s, ((self.crc >> self.n) & 1) ^ inv)
        else:
            width = imm & 15
            if imm & 256:                        # send ones, osr untouched
                bit = 1
            elif imm & 128:                      # MSB first
                bit, s.osr = s.osr >> 7, (s.osr << 1) & 0xFF
            else:
                bit, s.osr = s.osr & 1, s.osr >> 1
            self._send(s, bit)
            if imm & 16:
                self._feed(bit)
        self.n += 1
        if self.n < width:
            return False
        self.n = 0
        return True

    # ---- receive (runs in the background once armed) ----
    def _xfer_rx(self, s, imm):
        if imm & 64:                             # arm and wait for SYNC
            if self.rx == "off":
                self.rx, self.zeros, self.prev_bit = "hunt", 0, 0
                self.eop, self.error, self.byte = False, False, None
                self.prev_line, self.phase = 0, 0
                return False
            return self.rx == "data"
        if self.byte is not None:
            s.isr, self.byte = self.byte, None
            return True
        return self.eop

    def _receive(self, dp, dm):
        if dp != self.prev_line:                 # resynchronise on every edge
            self.prev_line, self.phase = dp, 0
        else:
            self.phase = 0 if self.phase + 1 >= self.period else self.phase + 1
        if self.phase != self.period // 2:
            return
        if not dp and not dm:                    # SE0
            if self.rx == "data":
                self.eop, self.rx = True, "off"
                self.error |= self.count != 0
            return
        bit = int(dp == self.prev_bit) if self.nrzi else dp
        self.prev_bit = dp
        if self.rx == "hunt":
            if bit and self.zeros >= 3:
                self.rx, self.rx_run, self.rx_last = "data", 1, 1
                self.shift, self.count = 0, 0
            self.zeros = 0 if bit else self.zeros + 1
            return
        if self.stuff and self.rx_run == self.stuff_len:  # drop stuffed bit
            self.error |= bit != (1 - self.rx_last if self.stuff_both else 0)
            self.rx_run, self.rx_last = int(self.stuff_both), bit
            return
        self.rx_run = self._next_run(self.rx_run, self.rx_last, bit)
        self.rx_last = bit
        self._feed(bit)
        self.shift = (self.shift >> 1) | (bit << 7)
        self.count += 1
        if self.count == 8:
            self.error |= self.byte is not None  # firmware fell behind
            self.byte, self.count = self.shift, 0
