"""Chip-level test: uses only the Tiny Tapeout pins (also works gate level)."""
from pathlib import Path
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge
from asm import assemble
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
    while not int(dut.uio_oe.value) & 1:
        await FallingEdge(dut.clk)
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
