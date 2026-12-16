"""补充定位默认 VPU 的指令边界。运行方法见 bend.md。"""
import numpy as np
import pytest

import bend_shadow
from opentpu import isa as I
from opentpu.bend_sim import TMEM, BendError
from opentpu.isasim import Config, Machine, SimError
from test_bend import both, words

MODES = (I.B_FULL, I.B_ROW, I.B_COL, I.B_SCALAR)
VSIG_OFF = ("VOP SIGMOID / SILU: this configuration's VPU has neither "
            "(Config.VSIG off: a target built without them)")
VMAC_OFF = ("VOP MAC: this configuration's VPU has no MAC "
            "(Config.VMAC off: a target built without it)")
DISABLED = {I.V_SIGMOID: VSIG_OFF, I.V_SILU: VSIG_OFF, I.V_MAC: VMAC_OFF}


def vector(func, mode, rng):
    # 保持 test_vop_vectors 的指令布局和随机数消耗顺序。
    rows, cols = 3, 37
    if func == I.V_ARGMAX:
        return I.argmax(3000, 0, rows, cols, drs=2, ars=cols)
    if func == I.V_OUTER:
        return I.outer(3000, 2000, 1000, 1500, rows, cols, drs=cols, brs=cols)
    return I.vop(func, 3000, 0, 1000, rows, cols, drs=cols, ars=cols, brs=cols,
                 bmode=mode, imm=float(rng.standard_normal()))


def check_rejection(m, program, func):
    server = bend_shadow._server(m.cfg)
    server.put(0, TMEM, 0, m.slices[0].tmem)
    server.load([program])
    with pytest.raises(SimError) as py:
        m.run()
    with pytest.raises(BendError) as bend:
        server.run()
    assert str(py.value) == DISABLED[func], py.value
    assert (bend.value.code, bend.value.sid) == (33, 0), bend.value
    assert str(bend.value) == "slice 0: VOP: bad func at pc 0 (aux 0x0)", bend.value


def main():
    cfg = Config(S=1, D=32, MCOLS=8, TMEM_WORDS=4096, DRAM_BYTES=1 << 12)
    assert not cfg.VSIG and not cfg.VMAC
    assert not bend_shadow.TODO, "unset OTPU_BEND_TODO to prevent skipped comparisons"
    assert DISABLED.keys() <= I.VFUNCS.keys()
    rng = np.random.default_rng(1)
    same = rejected = 0
    for func, name in sorted(I.VFUNCS.items()):
        for mode in MODES:
            program = [vector(func, mode, rng), I.halt()]
            m = Machine(cfg, [program], [None])
            m.slices[0].tmem[:] = words(rng, cfg.TMEM_WORDS)
            if func in DISABLED:
                check_rejection(m, program, func)
                rejected += 1
            else:
                result = both(m)
                assert result == "same", (func, mode, result)
                same += 1
        print(func, name, "x4", "same" if func not in DISABLED else
              f"rejected | Python: {DISABLED[func]} | Bend: 33 VOP: bad func")
    print(f"{same} bit-identical runs, {rejected} rejections with different diagnostics")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to keep comparison checks enabled")
    try:
        main()
    finally:
        for machine in bend_shadow._bend.values():
            machine.close()
        bend_shadow._bend.clear()
