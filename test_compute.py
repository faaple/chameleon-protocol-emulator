"""Compute instructions: encoding and behaviour in the model."""
import pytest
from asm import assemble
from isa import decode, encode
from model import State, step

def run(source, steps, **regs):
    prog, s = assemble(source), State(**regs)
    for _ in range(steps):
        step(prog, s)
    return s

@pytest.mark.parametrize("line,reg,value", [
    ("mov osr, isr", "osr", 0x5A), ("mov isr, osr", "isr", 0xC3),
    ("mov x, isr", "x", 0x5A), ("mov osr, 0x42", "osr", 0x42),
    ("mov isr, x", "isr", 0x34), ("xor isr, 0xff", "isr", 0xA5),
    ("and isr, 0x0f", "isr", 0x0A), ("add isr, 0xff", "isr", 0x59),
    ("mov y, isr", "y", 0x5A), ("xor isr, y", "isr", 0x5B),
    ("add isr, y", "isr", 0x5B), ("mov isr, y", "isr", 1)])
def test_operation(line, reg, value):
    s = run(line + "\nend: jmp end", 1, isr=0x5A, osr=0xC3, x=0x234, y=1)
    assert getattr(s, reg) == value
    word = assemble(line)[0]
    assert encode(decode(word)) == word

def test_zero_condition():
    src = "xor isr, 7\njcond zero 1 yes\nno: jmp no\nyes: jmp yes"
    assert run(src, 2, isr=7).pc == 3
    assert run(src, 2, isr=8).pc == 2

def test_rejects_bad_constant():
    with pytest.raises(ValueError):
        assemble("xor isr, 256")

def test_every_program_assembles_and_fits():
    from pathlib import Path
    for f in (Path(__file__).parent / "programs").glob("*.s"):
        assert len(assemble(f.read_text())) <= 64, f.name

def test_clash_condition():
    src = "cfg watch, 0\nout 8, msb\njcond clash 1 yes\nno: jmp no\nyes: jmp yes"
    prog = assemble(src)
    for level, osr, pc in ((0, 0x80, 4), (1, 0x80, 3), (0, 0x00, 3)):
        s = State(osr=osr)
        for _ in range(3):
            step(prog, s, pins_in=level)
        assert s.pc == pc
