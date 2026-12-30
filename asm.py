"""Two-pass assembler.  Usage: python asm.py prog.s  (prints hex words)"""
import re, sys
from isa import Instr, IMM_OPS, encode

FLAGS = {"set": {"0": 0, "1": 1}, "waitp": {"0": 0, "1": 1},
         "dir": {"in": 0, "out": 1}, "out": {"lsb": 0, "msb": 1},
         "outod": {"lsb": 0, "msb": 1}, "in": {"lsb": 0, "msb": 1}}

def assemble(src):
    lines, labels = [], {}
    for n, raw in enumerate(src.splitlines(), 1):   # pass 1: labels
        text = raw.split(";")[0].strip().lower()
        m = re.match(r"(\w+):\s*(.*)", text)
        if m:
            if m[1] in labels:
                raise ValueError(f"line {n}: duplicate label {m[1]}")
            labels[m[1]], text = len(lines), m[2]
        if text:
            lines.append((n, text))
    words = []
    for n, text in lines:                           # pass 2: encode
        try:
            delay = 0
            m = re.search(r"\[(\d+)\]$", text)
            if m:
                delay, text = int(m[1]), text[:m.start()]
            op, *args = text.replace(",", " ").split()
            want = 1 if op in IMM_OPS else 2 if op in FLAGS else 0
            if len(args) != want:
                raise ValueError(f"{op} takes {want} operand(s)")
            if op in IMM_OPS:
                if delay:
                    raise ValueError(f"{op} takes no delay")
                a = args[0]
                i = Instr(op, imm=labels[a] if a in labels else int(a))
            elif op in FLAGS:
                i = Instr(op, int(args[0]), FLAGS[op][args[1]], delay)
            else:
                i = Instr(op, delay=delay)
            words.append(encode(i))
        except (ValueError, KeyError) as e:
            raise ValueError(f"line {n}: {e}") from None
    return words

if __name__ == "__main__":
    for w in assemble(open(sys.argv[1]).read()):
        print(f"{w:04x}")
