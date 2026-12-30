# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles
from cocotb.triggers import FallingEdge
from pathlib import Path
from asm import assemble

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

    async def start(self, name):
        words = assemble((PROGRAMS / name).read_text())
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
