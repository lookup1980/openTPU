"""Print the m4 MLP example. From the repo root use PYTHONPATH=.:tests python docs/study/mlp_trace.py."""
from collections import Counter

import numpy as np

from conftest import rel
from test_kernels import mlp_args
from opentpu import isa, target
from opentpu.kernels import mlp
from opentpu.runtime import compile_kernel, run

cfg = target.config("ypcb-00338:m4", DRAM_BYTES=16 << 20)
args, expected = mlp_args(np.random.default_rng(0), M=1, H=1024, Fd=2048)
compiled, images = compile_kernel(mlp, cfg, **args)
program, = compiled.programs
counts = Counter(ins.op for ins in program)
for op in ("LD", "QACT", "MM", "VOP", "ST", "HALT"):
    print(op, counts[getattr(isa, op)])
print("MM ACC", sum(bool(i.flags & isa.F_ACC) for i in program if i.op == isa.MM))
print("first QACT", next(i for i in program if i.op == isa.QACT))
pc, mm = next((pc, i) for pc, i in enumerate(program) if i.op == isa.MM)
print("first MM", pc, mm)
result = run(compiled, images, "isa")
print(result.stats)
print("relative L2", rel(result.outputs["out"], expected))
