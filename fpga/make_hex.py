"""Assemble every program into fpga/pico/hex/ (run on the PC)."""
import sys
from pathlib import Path
root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
from asm import assemble

for f in (root / "programs").glob("*.s"):
    words = assemble(f.read_text())
    out = root / "fpga" / "pico" / "hex" / (f.stem + ".hex")
    out.write_text("".join(f"{w:04x}\n" for w in words))
