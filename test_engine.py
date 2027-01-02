"""Lockstep test: engine.v against model.py. Run: python run_rtl.py"""
import random
from pathlib import Path
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from asm import assemble
from isa import Instr, OPS, PIN_RANGE, IMM_OPS, encode
from model import State, step
from test_usb import PAYLOADS, J, data_packet, encode_packet
from hostlib import PREAMBLE, udp_frame

def random_instr(rng):
    op = rng.choice(OPS + ["xfer", "xfer", "alu", "alu", "alu"])
    if op == "alu":
        k = rng.choice([0, 1, 255, rng.randrange(256)])
        return encode(Instr(op, imm=rng.randint(1, 15) << 8 | k))
    if op == "cfg":
        reg = rng.randrange(16)
        byte = rng.randrange(256)
        val = {0: rng.randrange(8), 1: rng.choice([16, 16, rng.randint(8, 22)]),
               2: rng.randint(2, 8), 3: rng.randrange(5),
               9: rng.randrange(4) << 6 | rng.randint(0, 32),
               10: rng.randrange(2) << 4 | rng.randint(2, 7),
               15: rng.randrange(2) << 7 | rng.randint(0, 23)}.get(reg, byte)
        return encode(Instr(op, imm=reg << 8 | val))
    if op == "xfer":
        imm = rng.choice([rng.randint(1, 8), rng.randint(1, 8) | 16, 32, 64,
                          2048 | 64, 2048 | 8, rng.randint(1, 8) | 128,
                          rng.randint(1, 8) | 144, rng.randint(1, 8) | 256])
        return encode(Instr(op, imm=imm))
    if op in ("jpin", "jcond"):
        lo, hi = PIN_RANGE[op]
        return encode(Instr(op, rng.randint(lo, hi), rng.randint(0, 1),
                            rng.randint(0, 63)))
    if op in IMM_OPS:
        top = {"wait": 6, "ldx": 4, "djnz": 63, "jmp": 63}[op]
        return encode(Instr(op, imm=rng.randint(0, top)))
    lo, hi = PIN_RANGE.get(op, (0, 0))
    delay = rng.choice([0, 0, 0, 1, 2, rng.randint(0, 63)])
    return encode(Instr(op, rng.randint(lo, hi), rng.randint(0, 1), delay))

async def lockstep(dut, prog, cycles, rng, tag, stimulus=None, queue=None):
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
        if stimulus is not None:           # recorded line, host always ready
            pins, ready = stimulus[min(n, len(stimulus) - 1)], True
        if queue is not None:              # a packet waiting in the FIFO
            tx = queue[0] if queue else None
        dut.pins_in.value = pins
        dut.tx_valid.value = int(tx is not None)
        dut.tx_data.value = tx or 0
        dut.rx_ready.value = int(ready)
        await Timer(1, unit="ns")          # handshakes are combinational
        hw_take = int(dut.tx_take.value)
        hw_rx = int(dut.rx_data.value) if int(dut.rx_valid.value) else None
        hw_status = int(dut.status_data.value) if int(dut.status_we.value) else None
        before = len(s.ser.status)
        taken, pushed = step(prog, s, pins, tx, ready)
        status = s.ser.status[-1] if len(s.ser.status) > before else None
        if taken and queue is not None:
            queue.pop(0)
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")
        hw = (hw_take, hw_rx, hw_status, *(int(getattr(dut, k).value) for k in
              ("pc", "x", "osr", "isr", "pin_out", "pin_oe", "underrun")))
        ref = (int(taken), pushed, status, s.pc, s.x, s.osr, s.isr,
               (s.out >> 8) & 0xFFFF, (s.oe >> 8) & 0xFFFF, int(s.ser.underrun))
        assert hw == ref, f"{tag}, cycle {n}: rtl {hw} != model {ref}"
        await FallingEdge(dut.clk)

@cocotb.test()
async def example_programs(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    for f in sorted((Path(__file__).parent / "programs").glob("*.s")):
        await lockstep(dut, assemble(f.read_text()), 5000, random.Random(1), f.name)

@cocotb.test()
async def random_programs(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    for seed in range(300):
        rng = random.Random(seed)
        prog = [random_instr(rng) for _ in range(64)]
        await lockstep(dut, prog, 500, rng, f"seed {seed}")

@cocotb.test()
async def usb_packets(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    load = lambda n: assemble((Path(__file__).parent / "programs" / n).read_text())
    for period in (40, 5):                       # low speed and full speed
        def retime(words):
            return [(w & 0xFF00) | period if w >> 8 == 0xE2 else w for w in words]
        for k, payload in enumerate(PAYLOADS[:8]):
            queue = [0x80, 0xC3, *payload]
            await lockstep(dut, retime(load("usb_tx.s")), 140 * period,
                           random.Random(k), f"tx {period} {k}", queue=queue)
            bits = data_packet(0x4B, payload)
            if k % 4 == 3:
                bits[11] ^= 1                    # also a corrupted packet
            line = [J] * 5 + encode_packet(bits) + [J] * 10
            wave = [dp << 16 | dm << 17 for dp, dm in line for _ in range(period)]
            await lockstep(dut, retime(load("usb_rx.s")), len(wave),
                           random.Random(k), f"rx {period} {k}", stimulus=wave)

@cocotb.test()
async def ethernet_frame(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    prog = assemble((Path(__file__).parent / "programs" / "eth_tx.s").read_text())
    queue = list(PREAMBLE + udp_frame(b"lockstep"))
    await lockstep(dut, prog, 4500, random.Random(3), "eth", queue=queue)
