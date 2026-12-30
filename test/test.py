# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

def tx(dut):
    return (int(dut.uo_out.value) >> 4) & 1


@cocotb.test()
async def test_project(dut):
    dut._log.info("Start")

    # Set the clock period to 20 ns (50 MHz)
    clock = Clock(dut.clk, 20, unit="ns")
    cocotb.start_soon(clock.start())

    # Reset
    dut._log.info("Reset")
    dut.ena.value = 1
    dut.ui_in.value = 0xA5
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)

    dut._log.info("Test project behavior")

    for _ in range(20 * 434):          # wait for start bit
        if tx(dut) == 0:
            break
        await ClockCycles(dut.clk, 1)
    await ClockCycles(dut.clk, 260)    # middle of the bit

    bits = []
    for _ in range(10):
        bits.append(tx(dut))
        await ClockCycles(dut.clk, 434)
    assert bits == [0] + [(0xA5 >> i) & 1 for i in range(8)] + [1]