from pathlib import Path
from cocotb_tools.runner import get_runner

here = Path(__file__).parent.resolve()
sim = get_runner("icarus")
sim.build(sources=[f for d in ("engine", "serial") for f in (here / "src" / d).glob("*.v")], hdl_toplevel="engine",
          timescale=("1ns", "1ps"), always=True)
sim.test(hdl_toplevel="engine", test_module="test_engine")
