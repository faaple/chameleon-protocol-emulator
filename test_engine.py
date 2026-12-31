"""Lockstep test: engine.v against model.py. Run: python run_rtl.py"""
import random
from pathlib import Path
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from asm import assemble
from isa import Instr, OPS, PIN_RANGE, IMM_OPS, encode
from model import State, step

def random_instr(rng):
    op = rng.choice(OPS[:12])   # engine.v has no jpin/jcond/cfg/xfer yet
    if op in IMM_OPS:
        top = {"wait": 6, "ldx": 4, "djnz": 63, "jmp": 63}[op]
        return encode(Instr(op, imm=rng.randint(0, top)))
    lo, hi = PIN_RANGE.get(op, (0, 0))
    delay = rng.choice([0, 0, 0, 1, 2, rng.randint(0, 63)])
    return encode(Instr(op, rng.randint(lo, hi), rng.randint(0, 1), delay))

async def lockstep(dut, prog, cycles, rng, tag):
    prog = prog + [0] * (64 - len(prog))   # hardware wraps at 64 words
    await FallingEdge(dut.clk)
    dut.rst_n.value = 0
    dut.tx_valid.value = 0
    dut.rx_ready.value = 0
    dut.pins_in.value = 0
    dut.tx_data.value = 0
    for addr, word in enumerate(prog):
        dut.prog_we.value = 1
        dut.prog_addr.value = addr
        dut.prog_data.value = word
        await FallingEdge(dut.clk)
    dut.prog_we.value = 0
    dut.rst_n.value = 1
    s, pins = State(), 0
    for n in range(cycles):
        if rng.random() < 0.2:
            pins = rng.getrandbits(24)
        tx = rng.getrandbits(8) if rng.random() < 0.5 else None
        ready = rng.random() < 0.5
        dut.pins_in.value = pins
        dut.tx_valid.value = int(tx is not None)
        dut.tx_data.value = tx or 0
        dut.rx_ready.value = int(ready)
        await Timer(1, unit="ns")          # handshakes are combinational
        hw_take = int(dut.tx_take.value)
        hw_rx = int(dut.rx_data.value) if int(dut.rx_valid.value) else None
        taken, pushed = step(prog, s, pins, tx, ready)
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")
        hw = (hw_take, hw_rx, *(int(getattr(dut, k).value) for k in
              ("pc", "x", "osr", "isr", "pin_out", "pin_oe")))
        ref = (int(taken), pushed, s.pc, s.x, s.osr, s.isr, s.out >> 8, s.oe >> 8)
        assert hw == ref, f"{tag}, cycle {n}: rtl {hw} != model {ref}"
        await FallingEdge(dut.clk)

@cocotb.test()
async def example_programs(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    for f in sorted((Path(__file__).parent / "programs").glob("*.s")):
        if f.name.startswith("usb_"):     # model only until engine.v has cfg/xfer
            continue
        await lockstep(dut, assemble(f.read_text()), 5000, random.Random(1), f.name)

@cocotb.test()
async def random_programs(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    for seed in range(300):
        rng = random.Random(seed)
        prog = [random_instr(rng) for _ in range(64)]
        await lockstep(dut, prog, 500, rng, f"seed {seed}")
