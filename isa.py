"""Instruction set: the single source of truth for assembler, model and tests.

16-bit word: op[15:12], then either
  pin[11:7] flag[6] delay[5:0]   (pin instructions, PULL, PUSH)
  imm[11:0]                      (WAIT, LDX, DJNZ, JMP)
Pins: 0-7 = ui_in, 8-15 = uo_out, 16-23 = uio.
"""
from dataclasses import dataclass

OPS = ["set", "dir", "out", "outod", "in", "waitp",
       "pull", "push", "wait", "ldx", "djnz", "jmp",
       "jpin", "jcond", "cfg", "xfer"]
# "alu" is not an opcode of its own: it is PUSH with bits 11:8 nonzero.
# imm = selector << 8 | constant
ALU = {"mov osr, isr": 1, "mov isr, osr": 2, "mov x, isr": 3, "mov osr, k": 4,
       "mov isr, x": 5, "xor isr, k": 6, "and isr, k": 7, "add isr, k": 8,
       "mov y, isr": 9, "xor isr, y": 10, "add isr, y": 11, "mov isr, y": 12}
IMM_OPS = {"wait", "ldx", "djnz", "jmp", "cfg", "xfer"}
CONDS = ["txe", "eop", "crcok", "isr0", "isr1", "err", "zero", "clash", "lost"]
CFG = ["mode", "pins", "period", "crc", "status", "poly0", "poly1", "poly2",
       "poly3", "crcfmt", "stuff", "res0", "res1", "res2", "res3", "watch"]
PIN_RANGE = {"set": (8, 23), "dir": (16, 23), "out": (8, 23),
             "outod": (16, 23), "in": (0, 23), "waitp": (0, 23),
             "jpin": (0, 23), "jcond": (0, len(CONDS) - 1)}

@dataclass(frozen=True)
class Instr:
    op: str
    pin: int = 0
    flag: int = 0   # value / direction (1=output) / bit order (1=MSB first)
    delay: int = 0  # extra cycles after the instruction completes
    imm: int = 0

def check(i):
    if i.op == "alu":
        if not 0x100 <= i.imm < 4096:
            raise ValueError("bad compute instruction")
        return
    if i.op not in OPS:
        raise ValueError(f"unknown op {i.op}")
    if i.op in IMM_OPS:
        if not 0 <= i.imm < 4096:
            raise ValueError("immediate must be 0..4095")
        return
    lo, hi = PIN_RANGE.get(i.op, (0, 0))
    if not lo <= i.pin <= hi:
        raise ValueError(f"{i.op}: pin must be {lo}..{hi}")
    if i.flag not in (0, 1) or not 0 <= i.delay < 64:
        raise ValueError("flag must be 0/1 and delay 0..63")

def encode(i):
    check(i)
    if i.op == "alu":
        return OPS.index("push") << 12 | i.imm
    word = OPS.index(i.op) << 12
    if i.op in IMM_OPS:
        return word | i.imm
    return word | (i.pin << 7) | (i.flag << 6) | i.delay

def decode(w):
    op = OPS[w >> 12]  # opcodes 12-15 are reserved and raise here
    if op in IMM_OPS:
        return Instr(op, imm=w & 0xFFF)
    if op == "push" and w & 0x0F00:
        return Instr("alu", imm=w & 0xFFF)
    return Instr(op, pin=(w >> 7) & 31, flag=(w >> 6) & 1, delay=w & 63)
