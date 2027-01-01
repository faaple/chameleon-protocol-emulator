"""Line-coding hardware for cfg/xfer: NRZI, bit stuffing, CRC, clock recovery.

D+ is the 'pins' setting, D- is the next pin. Low-speed USB: J = (0,1).
"""
CRCS = {0: None, 1: (5, 0x14, 0x06), 2: (16, 0xA001, 0xB001),
        3: (32, 0xEDB88320, 0xDEBB20E3)}  # width, poly, residue

def crc_bit(crc, bit, poly):
    return (crc >> 1) ^ poly if (crc ^ bit) & 1 else crc >> 1

class Serial:
    def __init__(self):
        self.base, self.period, self.nrzi, self.stuff = 16, 40, True, True
        self.kind, self.crc, self.status = 0, 0, []
        self.manch, self.mid, self.mid_bit = False, False, 0
        # transmit
        self.timer, self.late, self.sending, self.underrun = 0, 0, False, False
        self.level, self.ones, self.n, self.tail = 0, 0, 0, 0
        self.rx_ones = 0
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
            self.kind = val
            self.crc = (1 << CRCS[val][0]) - 1 if val else 0
        else:
            self.status.append(val)

    def crc_ok(self):
        return bool(self.kind) and self.crc == CRCS[self.kind][2]

    def _feed(self, bit):
        if self.kind:
            self.crc = crc_bit(self.crc, bit, CRCS[self.kind][1])

    def tick(self, pins, s):
        if self.timer:
            self.timer -= 1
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
            self.level, self.ones, self.sending, self.late = 0, 0, True, 0
        self.level = self.level ^ (not bit) if self.nrzi else bit
        if self.manch:
            self._drive(s, int(not bit), int(bool(bit)))
            self.mid, self.mid_bit = True, int(bool(bit))
        else:
            self._drive(s, int(self.level), int(not self.level))
        self.ones = min(self.ones + 1, 7) if bit else 0

    def xfer(self, s, imm):
        """Returns True when the instruction has finished."""
        if imm >> 11:
            return self._xfer_rx(s, imm)
        if self.timer:
            return False
        if self.stuff and self.ones == 6:        # inserted zero comes first
            self._send(s, 0)
            return False
        if imm & 64:                             # EOP: SE0, SE0, J, release
            self.tail += 1
            if self.manch:
                self._drive(s, int(self.tail < 4), 0)
                if self.tail < 4:
                    return False
                self.tail, self.sending, self.ones = 0, False, 0
                return True
            if self.tail <= 2:
                self._drive(s, 0, 0)
            elif self.tail == 3:
                self._drive(s, 0, 1)
            else:
                s.oe &= ~(3 << self.base)
                self.tail, self.sending, self.ones = 0, False, 0
                return True
            return False
        if imm & 32:                             # send inverted CRC
            if not self.kind:
                return True
            width = CRCS[self.kind][0]
            self._send(s, ((self.crc >> self.n) & 1) ^ 1)
        else:
            width = imm & 15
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
                self.rx, self.rx_ones, self.shift, self.count = "data", 1, 0, 0
            self.zeros = 0 if bit else self.zeros + 1
            return
        if self.stuff and self.rx_ones == 6:     # drop the stuffed zero
            self.error |= bit == 1
            self.rx_ones = 0
            return
        self.rx_ones = min(self.rx_ones + 1, 7) if bit else 0
        self._feed(bit)
        self.shift = (self.shift >> 1) | (bit << 7)
        self.count += 1
        if self.count == 8:
            self.error |= self.byte is not None  # firmware fell behind
            self.byte, self.count = self.shift, 0
