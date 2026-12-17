"""Review 02. Run at repo root with PYTHONPATH=.:tests and the study environment."""
from pathlib import Path

import numpy as np

from opentpu import isa, isasim, profile, rtlsim, target
from opentpu.kernels import mlp
from opentpu.runtime import compile_kernel
from test_kernels import mlp_args


def first_dot(s):
    """Reconstruct output zero from the quantized operands in the ISA machine."""
    x = s.act[0, :1024].astype(np.int64).reshape(8, 4, 32)
    w = s.dram[0x2000:0x2400].view(np.int8).astype(np.int64).reshape(8, 4, 32)
    sa = s.ascale[0, 0]
    sw = s.dram[0x202000:0x202004].view('<f4')[0]
    shifts = 16 - s.adoff[0, :8].astype(np.int64) - s.dram[0x202004:0x20200c, None]
    assert shifts.min() >= 0  # This particular input never drops a group.
    dots = (x * w).sum(axis=2)
    blocks = (dots << shifts).sum(axis=1)
    acc = blocks.sum()
    sap = sa * np.float32(2.0 ** -16)
    y = (np.float32(acc) * sw) * sap
    print('x[:8]', x[0, 0, :8], 'w[:8]', w[0, 0, :8])
    print('block 0 dots', dots[0], 'shifts', shifts[0])
    print('block contributions', blocks.tolist())
    print('acc', acc, 'Sw', sw, 'Sa', sa, 'Sa_scaled', sap, 'y', y, hex(int(y.view(np.uint32))))
    assert y.view(np.uint32) == s.tmem[0x1404]
    return int(acc), int(sw.view(np.uint32)), int(sap.view(np.uint32))


def main():
    t = 'ypcb-00338:m4'
    cfg = target.config(t, DRAM_BYTES=16 << 20)
    args, _ = mlp_args(np.random.default_rng(0), M=1, H=1024, Fd=2048)
    compiled, images = compile_kernel(mlp, cfg, **args)
    programs = compiled.programs
    gate = programs[0][7]
    assert gate.op == isa.MM and not gate.flags
    assert list(gate.w) == [0x2000, 0x202000, 0x1404, 0x80100, 0x400, 0x10100, 12]
    machine = isasim.Machine(cfg, programs, images)
    s = machine.slices[0]
    for _ in range(8):
        s.step()
    assert s.pc == 8
    expected = s.tmem[0x1404:0x1504].copy()  # Later instructions reuse this region.
    integer_row = first_dot(s)
    machine.run()

    # Bind an input-only monitor in a separate build. Keep the original simulation
    # as a control for the event stream, cycle count and final storage contents.
    opts = dict(axi=False, boot=False, dram_lat=8, trace=True, uarch=target.sim_uarch(t))
    sources = rtlsim.RTL_SOURCES
    probe = Path(__file__).resolve().with_name('slice_probe.sv')
    try:
        for observed in (False, True):
            if observed:
                rtlsim.RTL_SOURCES = [*sources, str(probe)]
            dram, tmem, st = rtlsim.run(cfg, programs, images, **opts)
            np.testing.assert_array_equal(dram[0], s.dram)
            np.testing.assert_array_equal(tmem[0], s.tmem)
            events = [line for line in st['trace'].splitlines() if line.startswith('T0 ')]
            if not observed:
                original = (events, st['cycles'], st['instructions'])
            else:
                assert original == (events, st['cycles'], st['instructions'])
    finally:
        rtlsim.RTL_SOURCES = sources

    log = Path('build/study/slice-trace.log')
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(st['trace'])
    p = profile.parse(st['trace'], cfg, programs)
    print('pc op dispatch start release end')
    for rec in p.recs[:12]:
        print(rec.pc, rec.name, rec.dispatch, rec.start, rec.release, rec.end)
    rows = [line.split()[1:] for line in st['trace'].splitlines() if line.startswith('PROBE ')]
    writes = []
    for row in rows:
        if row[1] == 'write':
            c, _, addr, data = row
            writes.append((int(c), int(addr, 16), int(data, 16)))
    np.testing.assert_array_equal([a for _, a, _ in writes], np.arange(0x1404, 0x1504))
    np.testing.assert_array_equal([d for _, _, d in writes], expected)
    print('write intervals in cycles', np.unique(np.diff([c for c, _, _ in writes])))
    fifo = next(row for row in rows if row[1] == 'fifo')
    assert (int(fifo[2]), int(fifo[3], 16), int(fifo[4], 16)) == integer_row
    ram = [int(row[2], 16) for row in rows if row[1] == 'ram']
    assert ram == [int(expected[0])]
    # Print only the first occurrence of high-frequency DRAM events.
    seen = set()
    for row in rows:
        event = row[1]
        if event == 'write' and int(row[2], 16) not in (0x1404, 0x1405, 0x1503):
            continue
        if event in ('A', 'B', 'A_return', 'B_return', 'weight_in', 'scale_in') and event in seen:
            continue
        seen.add(event)
        print(*row)
    print(f'{len(writes)} writes matched, {st["cycles"]} cycles, full trace in {log}')


if __name__ == '__main__':
    main()
