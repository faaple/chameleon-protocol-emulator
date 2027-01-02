"""Chip-level test: uses only the Tiny Tapeout pins (also works gate level)."""
from pathlib import Path
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge
import zlib
from asm import assemble
from hostlib import (PREAMBLE, can_bytes, can_request, can_stuffed,
                     udp_frame)
from line_noise import waveform
from test_usb import J, data_packet, encode_packet

PROGRAMS = Path(__file__).resolve().parent.parent / "programs"

class Chip:
    def __init__(self, dut):
        self.dut, self.ui = dut, 0b0010_0001   # CS_n high, RX line idle

    def pin(self, n, v):
        self.ui = (self.ui & ~(1 << n)) | (int(v) << n)
        self.dut.ui_in.value = self.ui

    def out(self, n):
        return (int(self.dut.uo_out.value) >> n) & 1

    async def wait(self, n):
        await ClockCycles(self.dut.clk, n)
        await FallingEdge(self.dut.clk)

    async def spi(self, *data):
        got = []
        self.pin(5, 0)
        await self.wait(5)
        for byte in data:
            r = 0
            for i in range(7, -1, -1):
                self.pin(6, (byte >> i) & 1)
                await self.wait(5)
                r = (r << 1) | self.out(7)
                self.pin(7, 1)
                await self.wait(5)
                self.pin(7, 0)
            got.append(r)
        await self.wait(5)
        self.pin(5, 1)
        await self.wait(5)
        return got

    async def start(self, name, period=None):
        words = assemble((PROGRAMS / name).read_text())
        if period:                         # change the "cfg period" word
            words = [(w & 0xFF00) | period if w >> 8 == 0xE2 else w for w in words]
        await self.spi(2, 0)
        await self.spi(1, 0, *[b for w in words for b in (w >> 8, w & 255)])
        await self.spi(2, 1)

    async def read(self):
        _, status, data = await self.spi(4, 0, 0)
        return data if status & 2 else None

async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 16, unit="ns").start())
    chip = Chip(dut)
    dut.ena.value, dut.uio_in.value, dut.ui_in.value = 1, 0, chip.ui
    dut.rst_n.value = 0
    await chip.wait(5)
    dut.rst_n.value = 1
    await chip.wait(5)
    return chip

async def uart_capture(chip, result):
    while chip.out(0):
        await FallingEdge(chip.dut.clk)
    await chip.wait(260)                   # middle of the start bit
    bits = []
    for _ in range(10):
        bits.append(chip.out(0))
        await chip.wait(521)
    result.append(bits)

@cocotb.test()
async def uart_tx(dut):
    chip = await setup(dut)
    await chip.start("uart_tx.s")
    for byte in (0x00, 0xA5, 0xFF):
        result = []
        task = cocotb.start_soon(uart_capture(chip, result))
        await chip.spi(3, byte)
        await task
        assert result[0] == [0] + [(byte >> i) & 1 for i in range(8)] + [1]
        await chip.wait(600)

@cocotb.test()
async def uart_rx(dut):
    chip = await setup(dut)
    await chip.start("uart_rx.s")
    for byte in (0x5A, 0x00, 0xC3):
        assert await chip.read() is None
        for bit in [0] + [(byte >> i) & 1 for i in range(8)] + [1]:
            chip.pin(0, bit)
            await chip.wait(521)
        assert await chip.read() == byte

@cocotb.test()
async def spi_loopback(dut):
    chip = await setup(dut)
    await chip.start("spi.s")

    async def loop():                      # wire MOSI back to MISO
        while True:
            await FallingEdge(dut.clk)
            chip.pin(0, chip.out(0))

    task = cocotb.start_soon(loop())
    for byte in (0x96, 0x3C):
        await chip.spi(3, byte)
        await chip.wait(200)
        assert await chip.read() == byte
    task.cancel()

@cocotb.test()
async def usb_transmit(dut):
    chip = await setup(dut)
    await chip.start("usb_tx.s")
    payload = b"\x00\xff\x5a"
    await chip.spi(3, 0x80, 0xC3, *payload)
    want = encode_packet(data_packet(0xC3, payload))
    for _ in range(5000):
        if int(dut.uio_oe.value) & 1:
            break
        await FallingEdge(dut.clk)
    else:
        assert False, f"chip never drove D+, uio_oe={dut.uio_oe.value}"
    await chip.wait(20)
    for symbol in want:
        v = int(dut.uio_out.value)
        assert (v & 1, (v >> 1) & 1) == symbol
        await chip.wait(40)
    assert int(dut.uio_oe.value) & 3 == 0

@cocotb.test()
async def usb_receive(dut):
    chip = await setup(dut)
    dut.uio_in.value = 2                        # J: D- high
    await chip.start("usb_rx.s")
    bits = data_packet(0x4B, b"hello")
    for dp, dm in [J] * 4 + encode_packet(bits) + [J] * 4:
        dut.uio_in.value = dp | dm << 1
        await chip.wait(40)
    got, status = [], 0
    for _ in range(12):
        _, flags, byte = await chip.spi(4, 0, 0)
        status |= (flags >> 2) & 3
        if flags & 2:
            got.append(byte)
    assert status == 1 and [(b >> i) & 1 for b in got for i in range(8)] == bits


# ---- I2C: a fake target on uio[0]=SDA, uio[1]=SCL ----

async def i2c_probe(chip, address, ack, stretch=0):
    dut = chip.dut
    sda = scl = 1
    bits, highs, lows, events = [], [], [], []
    target_sda_low, hold, since, falls = False, 0, 0, 0
    for _ in range(40000):
        await FallingEdge(dut.clk)
        low = int(dut.uio_oe.value) & ~int(dut.uio_out.value)
        chip_releases_scl = not low & 2
        new_scl = int(chip_releases_scl and hold == 0)
        if hold and chip_releases_scl:     # stretch after the chip lets go
            hold -= 1
        new_sda = int(not (low & 1) and not target_sda_low)
        since += 1
        if scl and new_scl and new_sda != sda:
            events.append("start" if not new_sda else "stop")
        if new_scl and not scl:
            lows.append(since)
            since = 0
            bits.append(new_sda)
        elif scl and not new_scl:
            highs.append(since)
            since, hold = 0, stretch
            falls += 1                     # 1 = end of START, 9 = end of bit 8
            target_sda_low = ack and falls == 9
        sda, scl = new_sda, new_scl
        dut.uio_in.value = sda | scl << 1
        if "stop" in events:
            break
    assert events == ["start", "stop"], events
    assert int("".join(map(str, bits[:8])), 2) == address
    assert bits[8] == (0 if ack else 1)
    assert len(bits) == 10                 # 8 data, ACK, STOP
    assert min(highs[1:]) >= 240, highs    # standard mode: high >= 4.0 us
    assert min(lows) >= 282, lows          # low >= 4.7 us

async def i2c_case(dut, ack, stretch):
    chip = await setup(dut)
    dut.uio_in.value = 3
    await chip.start("i2c_probe.s")
    for address in (0xA0, 0x3D):
        task = cocotb.start_soon(i2c_probe(chip, address, ack, stretch))
        await chip.spi(3, address)
        await task
        await chip.wait(700)
        result = await chip.read()
        assert result is not None and result & 1 == (0 if ack else 1)

@cocotb.test()
async def i2c_ack(dut):
    await i2c_case(dut, True, 0)

@cocotb.test()
async def i2c_nack(dut):
    await i2c_case(dut, False, 0)

@cocotb.test()
async def i2c_clock_stretching(dut):
    await i2c_case(dut, True, 900)

# ---- full-speed USB: D+ = uio[1], D- = uio[0] ----

@cocotb.test()
async def usb_full_speed_transmit(dut):
    chip = await setup(dut)
    await chip.start("usb_tx.s", period=5)
    for payload in (b"", b"\x00\xff\x5a", b"\xff" * 8):
        want = encode_packet(data_packet(0xC3, payload))
        send = cocotb.start_soon(chip.spi(3, 0x80, 0xC3, *payload))
        while not int(dut.uio_oe.value) & 1:
            await FallingEdge(dut.clk)
        for symbol in want:                # check every clock
            for _ in range(5):
                v = int(dut.uio_out.value)
                assert (v & 1, (v >> 1) & 1) == symbol
                await FallingEdge(dut.clk)
        assert int(dut.uio_oe.value) & 3 == 0
        await send
        await chip.wait(50)

async def usb_receive_fs(dut, jitter_ns, skew_ns):
    chip = await setup(dut)
    dut.uio_in.value = 2
    await chip.start("usb_rx.s", period=5)
    for seed, payload in enumerate((b"", b"hello", b"\xff" * 8, bytes(8))):
        bits = data_packet(0x4B, payload)
        line = [J] * 5 + encode_packet(bits) + [J] * 10
        for dp, dm in waveform(line, 5.0, jitter_ns * 0.06, skew_ns * 0.06, seed):
            dut.uio_in.value = dp | dm << 1
            await FallingEdge(dut.clk)
        got, status = [], 0
        for _ in range(14):
            _, flags, byte = await chip.spi(4, 0, 0)
            status |= (flags >> 2) & 3
            if flags & 2:
                got.append(byte)
        assert status == 1 and [(b >> i) & 1 for b in got for i in range(8)] == bits

@cocotb.test()
async def usb_full_speed_receive(dut):
    await usb_receive_fs(dut, 0, 0)

@cocotb.test()
async def usb_full_speed_receive_jitter(dut):
    await usb_receive_fs(dut, 9, 0)

@cocotb.test()
async def usb_full_speed_receive_skew(dut):
    await usb_receive_fs(dut, 0, 16)
    await usb_receive_fs(dut, 0, -16)


# ---- two engines ----

def words_of(name, patch=None):
    words = assemble((PROGRAMS / name).read_text())
    return [patch.get(w, w) for w in words] if patch else words

async def load(chip, engine, name, patch=None):
    await chip.spi(5, engine)
    words = words_of(name, patch)
    await chip.spi(1, 0, *[b for w in words for b in (w >> 8, w & 255)])

async def pair(dut, name0, name1, owner=0):
    chip = await setup(dut)
    await load(chip, 0, name0)
    await load(chip, 1, name1)
    await chip.spi(6, owner >> 8, owner & 255)
    await chip.spi(2, 3)                       # start both on the same clock
    return chip

async def send(chip, engine, *data):
    await chip.spi(5, engine)
    await chip.spi(3, *data)

async def recv(chip, engine):
    await chip.spi(5, engine)
    got = []
    while (b := await chip.read()) is not None:
        got.append(b)
    return got

async def wires(dut, fn, chip=None):
    """External wiring: fn(uo, pulled_low) -> (ui bits 0..4, uio_in)."""
    while True:
        await FallingEdge(dut.clk)
        low = int(dut.uio_oe.value) & ~int(dut.uio_out.value) & 255
        ui, uio = fn(int(dut.uo_out.value), low)
        if chip:                  # so that host SPI writes keep the wired bits
            chip.ui = (chip.ui & 0xE0) | ui
            dut.ui_in.value = chip.ui
        else:
            dut.ui_in.value = (int(dut.ui_in.value) & 0xE0) | ui
        dut.uio_in.value = uio

@cocotb.test()
async def two_engines_uart_full_duplex(dut):
    chip = await pair(dut, "uart_tx.s", "uart_rx.s")
    cocotb.start_soon(wires(dut, lambda uo, low: (uo & 1, 0)))
    for byte in (0x00, 0xA5, 0x3C):
        await send(chip, 0, byte)
        await chip.wait(6000)
        assert await recv(chip, 1) == [byte]

@cocotb.test()
async def two_engines_spi_controller_and_target(dut):
    chip = await pair(dut, "spi.s", "spi_target.s", owner=0x0008)
    cocotb.start_soon(wires(dut, lambda uo, low: (
        (uo >> 3 & 1) | (uo >> 1 & 1) << 1 | (uo & 1) << 2 | (uo >> 2 & 1) << 3, 0)))
    for request, reply in ((0xC3, 0x96), (0x00, 0xFF), (0x5A, 0x01)):
        await send(chip, 1, reply)
        await chip.wait(20)
        await send(chip, 0, request)
        await chip.wait(300)
        assert await recv(chip, 0) == [reply]
        assert await recv(chip, 1) == [request]

@cocotb.test()
async def two_engines_i2c_controller_and_target(dut):
    chip = await pair(dut, "i2c_probe.s", "i2c_target.s", owner=0x0C00)
    def bus(uo, low):
        sda, scl = int(not low & 0b0101), int(not low & 0b1010)
        return 1, sda | scl << 1 | sda << 2 | scl << 3
    cocotb.start_soon(wires(dut, bus))
    for address in (0xA0, 0x3D):
        await send(chip, 0, address)
        await chip.wait(9000)
        result = await recv(chip, 0)
        assert len(result) == 1 and result[0] & 1 == 0, result   # ACK
        assert await recv(chip, 1) == [address]


@cocotb.test()
async def two_engines_ps2_device_and_host(dut):
    chip = await pair(dut, "ps2_host.s", "ps2_device.s", owner=0xC000)
    def bus(uo, low):
        return 1, (not low >> 6 & 1) << 6 | (not low >> 7 & 1) << 7
    cocotb.start_soon(wires(dut, bus))
    for byte in (0x1C, 0xF0):
        parity = 1 ^ (bin(byte).count("1") & 1)        # odd parity
        await send(chip, 1, byte, 2 | parity)
        await chip.wait(60000)
        assert await recv(chip, 0) == [byte, (parity << 7) | (byte >> 1)]

# ---- JTAG and SWD against fake targets ----

@cocotb.test()
async def jtag_read_idcode(dut):
    chip = await setup(dut)
    await chip.start("jtag_idcode.s")
    idcode, nxt = 0x4BA00477, {
        "reset": ("idle", "reset"), "idle": ("idle", "seldr"),
        "seldr": ("capture", "selir"), "capture": ("shift", "exit"),
        "shift": ("shift", "exit"), "selir": ("reset", "reset"), "exit": ("idle", "idle")}

    async def target():
        state, shift, tck = "exit", 0, 0
        while True:
            await FallingEdge(dut.clk)
            uo = int(dut.uo_out.value)
            new = uo >> 1 & 1
            if new and not tck:                    # rising TCK
                if state == "capture":
                    shift = idcode
                elif state == "shift":
                    shift = shift >> 1 | (uo & 1) << 31
                state = nxt[state][uo >> 2 & 1]
            elif tck and not new:                  # TDO changes on falling TCK
                chip.pin(0, shift & 1)
            tck = new

    cocotb.start_soon(target())
    await chip.spi(3, 1)
    await chip.wait(1500)
    got = await recv(chip, 0)
    assert int.from_bytes(bytes(got), "little") == idcode, got

@cocotb.test()
async def swd_read_dpidr(dut):
    chip = await setup(dut)
    await chip.start("swd_read.s")
    value = 0x2BA01477
    reply = [1, 0, 0] + [(value >> i) & 1 for i in range(32)]
    reply.append(bin(value).count("1") & 1)
    stream = [0x9E, 0xE7] + [0xFF] * 7 + [0x00, 0xA5]
    sent = []

    async def target():
        swclk, n, index = 0, 0, 0
        while True:
            await FallingEdge(dut.clk)
            oe, out = int(dut.uio_oe.value) & 1, int(dut.uio_out.value) & 1
            new = int(dut.uo_out.value) >> 1 & 1
            if new and not swclk:
                if oe:
                    sent.append(out)
                else:
                    n += 1                         # clock 1 is the turnaround
                    index = n - 1
            if not oe:
                dut.uio_in.value = reply[index] if index < len(reply) else 1
            swclk = new

    cocotb.start_soon(target())
    await chip.spi(3, *stream)
    await chip.wait(5000)
    got = await recv(chip, 0)
    want = [1] * 56 + [(b >> i) & 1 for b in stream for i in range(8)]
    assert sent[:len(want)] == want
    assert got[0] >> 5 == 1, got                   # ACK = OK
    assert int.from_bytes(bytes(got[1:5]), "little") == value, got
    assert got[5] >> 7 == reply[-1]

# ---- CAN (raw transmit) ----

@cocotb.test()
async def can_transmit_raw(dut):
    chip = await setup(dut)
    await chip.start("can_tx_raw.s")
    frame = can_bytes(0x123, b"\x00\x00\xff")
    await chip.spi(3, *frame)
    while chip.out(0):
        await FallingEdge(dut.clk)
    await chip.wait(60)
    got = []
    for _ in range(len(frame) * 8):
        got.append(chip.out(0))
        await chip.wait(120)
    assert got == [(b >> i) & 1 for b in frame for i in range(7, -1, -1)]


# ---- 10BASE-T transmit ----

@cocotb.test()
async def ethernet_transmit(dut):
    chip = await setup(dut)
    await chip.start("eth_tx.s")
    frame = udp_frame(b"hello from the chip")
    await chip.spi(3, *PREAMBLE, *frame)
    dplus = lambda: int(dut.uio_out.value) >> 4 & 1
    while not dplus():                     # first bit of 0x55 is 1: low then high
        await FallingEdge(dut.clk)
    for _ in range(1):
        await FallingEdge(dut.clk)
    bits = []
    for _ in range((len(PREAMBLE) + len(frame) + 4) * 8):
        second = int(dut.uio_out.value) >> 4 & 3
        for _ in range(3):
            await FallingEdge(dut.clk)
        first_of_next = int(dut.uio_out.value) >> 4 & 3
        for _ in range(3):
            await FallingEdge(dut.clk)
        assert second in (1, 2)
        bits.append(second & 1)
    data = bytes(sum(b << i for i, b in enumerate(bits[k:k + 8]))
                 for k in range(0, len(bits), 8))
    assert data[:8] == PREAMBLE
    assert data[8:-4] == frame
    assert data[-4:] == zlib.crc32(frame).to_bytes(4, "little")

@cocotb.test()
async def ethernet_link_pulse(dut):
    chip = await setup(dut)
    ldx = words_of("eth_tx.s")[7]
    await load(chip, 0, "eth_tx.s", {ldx: (ldx & 0xF000) | 1})   # short interval
    await chip.spi(2, 1)
    highs, run = [], 0
    for _ in range(20000):
        await FallingEdge(dut.clk)
        if int(dut.uio_out.value) >> 4 & 1:
            run += 1
        elif run:
            highs.append(run)
            run = 0
    assert highs and all(h == 6 for h in highs), highs       # 100 ns


# ---- programmable CRC and bit stuffing ----

async def sample_bits(chip, count, period):
    while chip.out(0):
        await FallingEdge(chip.dut.clk)
    await chip.wait(period // 2)
    got = []
    for _ in range(count):
        got.append(chip.out(0))
        await chip.wait(period)
    return got

def msb_bits(data):
    return [(b >> i) & 1 for b in data for i in range(7, -1, -1)]

async def can_bus(chip, count, ack_at):
    """Sample TXD from SOF; a fake receiver drives RXD low in bit ack_at."""
    while chip.out(0):
        await FallingEdge(chip.dut.clk)
    got = []
    for n in range(count):
        if ack_at is not None:
            chip.pin(0, n != ack_at)
        await chip.wait(60)                        # mid-bit
        got.append(chip.out(0))
        await chip.wait(60)
    return got

@cocotb.test()
async def can_transmit_hardware_stuffing_and_crc(dut):
    chip = await setup(dut)
    await chip.start("can_tx.s")
    for ident, data, acked in ((0x000, b"", True), (0x7FF, b"\xff" * 8, False),
                               (0x123, b"\x00\x00\xff", True)):
        want = msb_bits(can_bytes(ident, data))
        slot = len(can_stuffed(ident, data)) + 1   # after the CRC delimiter
        task = cocotb.start_soon(
            can_bus(chip, len(want), slot if acked else None))
        await chip.spi(3, *can_request(ident, data))
        assert await task == want
        await chip.wait(3000)
        _, status, _ = await chip.spi(4, 0, 0)
        assert (status >> 2) & 3 == (1 if acked else 2), status

@cocotb.test()
async def programmed_crc8(dut):
    chip = await setup(dut)
    await chip.start("crc8_demo.s")
    data = b"\x10123456789"                      # first bit 0 marks the start
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8C if crc & 1 else crc >> 1
    want = [(b >> i) & 1 for b in data + bytes([crc]) for i in range(8)]

    async def capture():
        while chip.out(0):
            await FallingEdge(dut.clk)
        await chip.wait(20)
        got = []
        for _ in want:
            got.append(chip.out(0))
            await chip.wait(40)
        return got

    task = cocotb.start_soon(capture())
    await chip.spi(3, *data)
    assert await task == want


# ---- compute instructions: the chip answers on its own ----

async def uart_exchange(chip, byte):
    for bit in [0] + [(byte >> i) & 1 for i in range(8)]:
        chip.pin(0, bit)
        await chip.wait(521)
    chip.pin(0, 1)                                 # stop bit; reply starts
    while chip.out(0):
        await FallingEdge(chip.dut.clk)
    await chip.wait(260 + 521)
    got = 0
    for i in range(8):
        got |= chip.out(0) << i
        await chip.wait(521)
    assert chip.out(0) == 1
    await chip.wait(1100)
    return got

@cocotb.test()
async def uart_responder_without_host(dut):
    chip = await setup(dut)
    await chip.start("uart_responder.s")
    for sent, reply in ((0x61, 0x41), (0x3F, 0x4B), (0x51, 0x71), (0x00, 0x20)):
        assert await uart_exchange(chip, sent) == reply

@cocotb.test()
async def i2c_target_matches_address(dut):
    chip = await pair(dut, "i2c_probe.s", "i2c_target_match.s", owner=0x0C00)
    def bus(uo, low):
        sda, scl = int(not low & 0b0101), int(not low & 0b1010)
        return 1, sda | scl << 1 | sda << 2 | scl << 3
    cocotb.start_soon(wires(dut, bus))
    for address, ours in ((0xA0, True), (0x3D, False), (0xA2, False), (0xA0, True)):
        await send(chip, 0, address)
        await chip.wait(9000)
        result = await recv(chip, 0)
        assert len(result) == 1 and result[0] & 1 == (0 if ours else 1), result
        assert await recv(chip, 1) == ([address] if ours else [])


# ---- firmware: UART variants ----

def frame_bits(byte, parity=None, stop=1):
    bits = [0] + [(byte >> i) & 1 for i in range(8)]
    return bits + ([] if parity is None else [parity]) + [stop]

async def line_in(chip, bits, period):
    for b in bits:
        chip.pin(0, b)
        await chip.wait(period)
    chip.pin(0, 1)
    await chip.wait(period)

async def line_out(chip, count, period):
    while chip.out(0):
        await FallingEdge(chip.dut.clk)
    await chip.wait(period // 2)
    got = []
    for _ in range(count):
        got.append(chip.out(0))
        await chip.wait(period)
    return got

async def uart_baud(dut, tag, period):
    chip = await setup(dut)
    await chip.start(f"uart_tx_{tag}.s")
    for byte in (0x00, 0x96):
        task = cocotb.start_soon(line_out(chip, 10, period))
        await chip.spi(3, byte)
        assert await task == frame_bits(byte)
        await chip.wait(period)
    await chip.start(f"uart_rx_{tag}.s")
    for byte in (0x5A, 0xFF):
        await line_in(chip, frame_bits(byte), period)
        assert await chip.read() == byte

@cocotb.test()
async def uart_9600_baud(dut):
    await uart_baud(dut, "9600", 6250)

@cocotb.test()
async def uart_1m_baud(dut):
    await uart_baud(dut, "1m", 60)

@cocotb.test()
async def uart_framing_error(dut):
    chip = await setup(dut)
    await chip.start("uart_rx_check.s")
    for stop, status in ((0, 2), (1, 0)):
        await line_in(chip, frame_bits(0x41, stop=stop), 521)
        _, flags, byte = await chip.spi(4, 0, 0)
        assert (flags >> 2) & 3 == status and bool(flags & 2) == bool(stop)
    assert byte == 0x41

@cocotb.test()
async def uart_parity(dut):
    chip = await setup(dut)
    await chip.start("uart_tx_parity.s")
    for byte in (0x07, 0x33):
        parity = bin(byte).count("1") & 1
        task = cocotb.start_soon(line_out(chip, 11, 521))
        await chip.spi(3, byte, parity)
        assert await task == frame_bits(byte, parity)
        await chip.wait(600)
    await chip.start("uart_rx_parity.s")
    await line_in(chip, frame_bits(0xA7, parity=1), 521)
    assert await chip.read() == 0xA7
    assert (await chip.read()) >> 7 == 1

# ---- firmware: SPI modes and multi-byte target ----

def spi_wiring(uo, low):
    return ((uo >> 3 & 1) | (uo >> 1 & 1) << 1 | (uo & 1) << 2 |
            (uo >> 2 & 1) << 3, 0)

async def spi_monitor(dut, mode, mosi, idle):
    """Samples MOSI on the edge the SPI mode defines."""
    sample_level = int(mode in (0, 3))          # rising for modes 0 and 3
    last = None
    while True:
        await FallingEdge(dut.clk)
        uo = int(dut.uo_out.value)
        sck, cs = uo >> 1 & 1, uo >> 2 & 1
        if last is not None and cs != last[1]:
            idle.append(sck)                     # SCK level when CS moves
        if last is not None and not cs and sck != last[0] and sck == sample_level:
            mosi.append(uo & 1)
        last = (sck, cs)

def to_bytes(bits):
    return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]

async def spi_mode_case(dut, mode):
    chip = await pair(dut, f"spi_mode{mode}.s", f"spi_target_mode{mode}.s", owner=0x0008)
    cocotb.start_soon(wires(dut, spi_wiring, chip))
    mosi, idle = [], []
    await chip.wait(20)
    cocotb.start_soon(spi_monitor(dut, mode, mosi, idle))
    for request, reply in ((0xC3, 0x96), (0x5A, 0x01)):
        await send(chip, 1, reply)
        await chip.wait(20)
        await send(chip, 0, request)
        await chip.wait(400)
        assert await recv(chip, 0) == [reply]
        assert await recv(chip, 1) == [request]
    assert to_bytes(mosi) == [0xC3, 0x5A]
    assert idle and set(idle) == {mode >> 1}      # CPOL

@cocotb.test()
async def spi_mode_0(dut):
    await spi_mode_case(dut, 0)

@cocotb.test()
async def spi_mode_1(dut):
    await spi_mode_case(dut, 1)

@cocotb.test()
async def spi_mode_2(dut):
    await spi_mode_case(dut, 2)

@cocotb.test()
async def spi_mode_3(dut):
    await spi_mode_case(dut, 3)

@cocotb.test()
async def spi_target_multi_byte(dut):
    chip = await pair(dut, "spi_mode0.s", "spi_target_burst.s", owner=0x0008)
    cocotb.start_soon(wires(dut, spi_wiring, chip))
    for request, reply in (([1, 2, 3, 4], [9, 8, 7, 6]), ([0xAA], [0x55])):
        extra = [0] if len(request) > 1 else []
        await send(chip, 1, *reply, *extra)      # one byte is fetched ahead
        await chip.wait(20)
        await send(chip, 0, *request)
        await chip.wait(1200)
        assert await recv(chip, 0) == reply
        assert await recv(chip, 1) == request

# ---- firmware: I2C register write and read ----

class I2CMemory:
    """Fake target at address 0x50 with a register pointer."""
    def __init__(self):
        self.mem, self.ptr = [0] * 256, 0
        self.highs, self.lows, self.events = [], [], []

    async def run(self, dut):
        scl = sda = 1
        pull = False                        # target holding SDA low
        since = 0
        state, shift, n, first = "idle", 0, 0, True
        while True:
            await FallingEdge(dut.clk)
            low = int(dut.uio_oe.value) & ~int(dut.uio_out.value)
            new_scl = int(not low & 2)
            new_sda = int(not (low & 1 or pull))
            since += 1
            if scl and new_scl and new_sda != sda:
                if not new_sda:
                    state, shift, n, first = "write", 0, 0, True
                    self.events.append("start")
                else:
                    state = "idle"
                    self.events.append("stop")
            elif new_scl and not scl:       # rising: sample
                if state != "idle":
                    self.lows.append(since)
                since, n = 0, n + 1
                if state == "write" and n <= 8:
                    shift = shift << 1 | new_sda
                elif state == "read" and n == 9 and new_sda:
                    state = "idle"          # NACK from the controller
            elif scl and not new_scl:       # falling: drive
                if state != "idle" and n:
                    self.highs.append(since)
                since = 0
                if state == "write" and n == 8:
                    if first:
                        ours = shift >> 1 == 0x50
                        pull, mode = ours, "read" if shift & 1 else "write"
                        if not ours:
                            state = "idle"
                    else:
                        pull = True
                elif n == 9:
                    pull, n = False, 0
                    if state == "write":
                        if first:
                            state, first, fresh = mode, False, True
                        else:
                            if fresh:
                                self.ptr, fresh = shift, False
                            else:
                                self.mem[self.ptr] = shift
                                self.ptr = (self.ptr + 1) & 255
                        shift = 0
                    elif state == "read":
                        self.ptr = (self.ptr + 1) & 255
                if state == "read":
                    pull = n < 8 and not (self.mem[self.ptr] >> (7 - n)) & 1
            scl, sda = new_scl, new_sda
            dut.uio_in.value = new_sda | new_scl << 1

async def i2c_memory_case(dut, program, min_high, min_low):
    chip = await setup(dut)
    dut.uio_in.value = 3
    await chip.start(program)
    target = I2CMemory()
    cocotb.start_soon(target.run(dut))
    slot = 7000 if min_low > 100 else 2500

    async def transaction(*data):
        await chip.spi(3, *data)
        await chip.wait(slot * (len(data) + 4))

    await transaction(0xA0, 0x10, 0xDE, 0xAD, 0x01)     # write 3 registers
    assert target.mem[0x10:0x13] == [0xDE, 0xAD, 0x01]
    await transaction(0xA0, 0x10)                       # set the pointer
    await chip.spi(3, 0xA1, 2)                          # read 3 bytes
    await chip.wait(slot * 7)
    assert await recv(chip, 0) == [0xDE, 0xAD, 0x01]
    assert target.events == ["start", "stop"] * 3, target.events
    assert min(target.highs) >= min_high and min(target.lows) >= min_low, (
        min(target.highs), min(target.lows))
    await transaction(0x22, 0x00)                       # nobody at 0x11
    _, flags, _ = await chip.spi(4, 0, 0)
    assert (flags >> 2) & 3 == 2

@cocotb.test()
async def i2c_write_read_100k(dut):
    await i2c_memory_case(dut, "i2c.s", 240, 282)       # 4.0 us / 4.7 us

@cocotb.test()
async def i2c_write_read_400k(dut):
    await i2c_memory_case(dut, "i2c_400k.s", 36, 78)    # 0.6 us / 1.3 us

# ---- firmware: SWD write, JTAG shifting, PS/2 command, CAN remote ----

@cocotb.test()
async def swd_write_register(dut):
    chip = await setup(dut)
    await chip.start("swd_write.s")
    value = 0x50000F00
    data = list(value.to_bytes(4, "little")) + [bin(value).count("1") & 1]
    header = [0x9E, 0xE7] + [0xFF] * 7 + [0x00, 0xA9]
    for ack, status in (([1, 0, 0], 1), ([0, 1, 0], 2)):
        sent = []

        async def target():
            swclk, n = 0, 0
            while True:
                await FallingEdge(dut.clk)
                oe, out = int(dut.uio_oe.value) & 1, int(dut.uio_out.value) & 1
                new = int(dut.uo_out.value) >> 1 & 1
                if new and not swclk:
                    if oe:
                        sent.append(out)
                    else:
                        n += 1
                if not oe:
                    dut.uio_in.value = ack[n - 1] if 1 <= n <= 3 else 1
                swclk = new

        task = cocotb.start_soon(target())
        await chip.spi(3, *header, *data)
        await chip.wait(6000)
        task.cancel()
        want = [1] * 56 + [(b >> i) & 1 for b in header for i in range(8)]
        assert sent[:len(want)] == want
        if status == 1:
            bits = sent[len(want):len(want) + 33]
            assert bits == [(value >> i) & 1 for i in range(32)] + [data[4]]
        else:
            assert len(sent) == len(want)          # never drives the data
        _, flags, ackbyte = await chip.spi(4, 0, 0)
        assert (flags >> 2) & 3 == status and ackbyte >> 5 == int("".join(map(str, ack[::-1])), 2)
        await chip.start("swd_write.s")

@cocotb.test()
async def jtag_general_shift(dut):
    chip = await setup(dut)
    await chip.start("jtag_shift.s")
    nxt = {"reset": ("idle", "reset"), "idle": ("idle", "seldr"),
           "seldr": ("capture", "selir"), "capture": ("shift", "exit"),
           "shift": ("shift", "exit"), "selir": ("reset", "reset"),
           "exit": ("pause", "update"), "update": ("idle", "seldr"),
           "pause": ("pause", "pause")}
    reg = {"state": "reset", "shift": 0, "updated": None}

    async def target():
        tck = 0
        while True:
            await FallingEdge(dut.clk)
            uo = int(dut.uo_out.value)
            new = uo >> 1 & 1
            if new and not tck:
                state = reg["state"]
                if state == "capture":
                    reg["shift"] = 0x4BA00477
                elif state == "shift":
                    reg["shift"] = reg["shift"] >> 1 | (uo & 1) << 31
                reg["state"] = nxt[state][uo >> 2 & 1]
                if reg["state"] == "update":
                    reg["updated"] = reg["shift"]
            elif tck and not new:
                chip.pin(0, reg["shift"] & 1)
            tck = new

    cocotb.start_soon(target())
    # reset, then idle -> shift-DR (TMS 0,1,0,0 LSB first); extra 0s idle first
    await chip.spi(3, 0, 0xFF, 0, 0x20)
    await chip.wait(1500)
    assert reg["state"] == "shift", reg["state"]
    await chip.spi(3, 1, 0x78, 1, 0x56, 1, 0x34, 2, 0x12, 0, 0x01)
    await chip.wait(3000)
    assert bytes(await recv(chip, 0)) == (0x4BA00477).to_bytes(4, "little")
    assert reg["updated"] == 0x12345678 and reg["state"] == "idle"

@cocotb.test()
async def ps2_host_to_device(dut):
    chip = await setup(dut)
    dut.uio_in.value = 0xC0
    await chip.start("ps2_send.s")
    got, device = [], {"clk": 1, "data": 1}

    async def bus():
        while True:
            await FallingEdge(dut.clk)
            low = int(dut.uio_oe.value) & ~int(dut.uio_out.value)
            clk = int(not low >> 6 & 1 and device["clk"])
            data = int(not low >> 7 & 1 and device["data"])
            dut.uio_in.value = clk << 6 | data << 7

    async def keyboard():
        def low(n):
            return (int(dut.uio_oe.value) & ~int(dut.uio_out.value)) >> n & 1
        while not low(6):
            await FallingEdge(dut.clk)
        held = 0
        while low(6):
            await FallingEdge(dut.clk)
            held += 1
        assert held >= 6000 and low(7)          # 100 us, then request to send
        for i in range(11):
            await chip.wait(1200)
            device["clk"] = 0
            await chip.wait(2400)
            if i < 10:                          # sample at the rising edge
                got.append(1 - low(7))
            device["clk"] = 1
            await chip.wait(1200)
            if i == 9:
                device["data"] = 0              # acknowledge

    cocotb.start_soon(bus())
    task = cocotb.start_soon(keyboard())
    parity = 1
    await chip.spi(3, 0xF4, 2 | (1 ^ bin(0xF4).count("1") & 1))
    await task
    device["data"] = 1
    await chip.wait(200)
    parity = 1 ^ (bin(0xF4).count("1") & 1)
    assert got == [(0xF4 >> i) & 1 for i in range(8)] + [parity, 1], got
    _, flags, _ = await chip.spi(4, 0, 0)
    assert (flags >> 2) & 3 == 1

@cocotb.test()
async def can_remote_frame(dut):
    chip = await setup(dut)
    await chip.start("can_tx.s")
    want = msb_bits(can_bytes(0x2A5, b"", remote=8))
    task = cocotb.start_soon(can_bus(chip, len(want), None))
    await chip.spi(3, *can_request(0x2A5, b"", remote=8))
    assert await task == want


# ---- arbitration: another controller wins the bus ----

def first_one_to_zero(frame_bits_, start):
    return next(i for i in range(start, len(frame_bits_)) if frame_bits_[i])

@cocotb.test()
async def can_arbitration_loss(dut):
    chip = await setup(dut)
    await chip.start("can_tx.s")
    ident, data = 0x7F0, b"\x11\x22"
    want = msb_bits(can_bytes(ident, data))
    lose_at = first_one_to_zero(want, 3)      # a recessive ID bit
    seen = []

    async def bus(other_wins):
        while chip.out(0):
            await FallingEdge(dut.clk)
        for n in range(len(want)):
            for k in range(120):              # RXD = wired AND of both nodes
                chip.pin(0, chip.out(0) and not (other_wins and n == lose_at))
                if k == 60:
                    seen.append(chip.out(0))
                await FallingEdge(dut.clk)

    for other_wins, status in ((True, 3), (False, 2)):
        seen.clear()
        task = cocotb.start_soon(bus(other_wins))
        await chip.spi(3, *can_request(ident, data))
        await task
        if other_wins:                        # silent from the lost bit on
            assert seen[:lose_at + 1] == want[:lose_at + 1]
            assert seen[lose_at + 1:] == [1] * (len(want) - lose_at - 1)
        else:                                 # the retry goes out complete
            assert seen == want
        await chip.wait(3000)
        _, flags, _ = await chip.spi(4, 0, 0)
        assert (flags >> 2) & 3 == status, (other_wins, flags)

@cocotb.test()
async def i2c_arbitration_loss(dut):
    chip = await setup(dut)
    dut.uio_in.value = 3
    await chip.start("i2c_multi_write.s")
    state = {"rival_bit": None, "rises": 0}

    async def bus():                          # rival controller + ACKing target
        scl, rises = 1, 0
        while True:
            await FallingEdge(dut.clk)
            low = int(dut.uio_oe.value) & ~int(dut.uio_out.value)
            new_scl = int(not low & 2)
            if new_scl and not scl:
                rises += 1
            rival = state["rival_bit"] == rises % 9 and rises <= 9
            ack = rises % 9 == 0 and rises > 0
            sda = int(not (low & 1 or rival or ack))
            if state.pop("restart", False):
                rises = 0
            scl = new_scl
            dut.uio_in.value = sda | new_scl << 1

    cocotb.start_soon(bus())
    for rival_bit, status in ((None, 1), (3, 3), (None, 1)):
        state["rival_bit"], state["restart"] = rival_bit, True
        await chip.wait(10)
        await chip.spi(3, 0xA0 if rival_bit is None else 0xF0, 0x55)
        await chip.wait(30000)
        _, flags, _ = await chip.spi(4, 0, 0)
        assert (flags >> 2) & 3 == status, (rival_bit, flags)
        assert int(dut.uio_oe.value) & 3 == 0     # bus released
