"""Two-pass assembler.  Usage: python asm.py prog.s  (prints hex words)"""
import re, sys
from isa import Instr, IMM_OPS, CONDS, CFG, ALU, encode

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
            if op in ("mov", "xor", "and", "add"):
                dst, src = args
                key, k = f"{op} {dst}, {src}", 0
                if key not in ALU:              # the source is a constant
                    key, k = f"{op} {dst}, k", int(src, 0)
                if delay or not 0 <= k < 256:
                    raise ValueError("constant must be 0..255, no delay")
                words.append(encode(Instr("alu", imm=ALU[key] << 8 | k)))
                continue
            if op in ("jpin", "jcond"):
                what, level, target = args
                sel = CONDS.index(what) if op == "jcond" else int(what)
                words.append(encode(Instr(op, sel, int(level), labels[target])))
                continue
            if op == "cfg":
                reg, val = args
                if not 0 <= int(val, 0) < 256:
                    raise ValueError("cfg value must be 0..255")
                words.append(encode(Instr(op, imm=CFG.index(reg) << 8 | int(val, 0))))
                continue
            if op == "xfer":
                way, what, *extra = args
                imm = (way == "rx") << 11
                if way not in ("tx", "rx") or any(e not in ("crc", "msb", "one") for e in extra):
                    raise ValueError("bad xfer")
                if what in ("crc", "eop", "sync"):
                    imm |= {"crc": 32, "eop": 64, "sync": 64}[what]
                else:
                    if not 1 <= int(what) <= 8:
                        raise ValueError("xfer length must be 1..8")
                    imm |= (int(what) | 16 * ("crc" in extra) | 128 * ("msb" in extra)
                            | 256 * ("one" in extra))
                words.append(encode(Instr(op, imm=imm)))
                continue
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
