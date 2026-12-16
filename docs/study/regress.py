"""Run disjoint pytest groups from the repository root. See reproduce.md for setup."""
import os
from pathlib import Path
import signal
import subprocess
import sys

parts = dict(
    audit='reset_audit x2_fpga',
    core='rtl wg_rtl aw_rtl',
    real='models_on_board_rtl cards',
    bend='bend',
    ram='migpair native_dram tech tech_ram x2_link coll_x2 coll_hub',
    fp='fp fp_rtl quant_rtl se_comp se_vpu dma_lda dma_ldq waitw_rtl vops stream_rtl icache_rtl',
    board='board bcuwg_board bcuwg_build bcu_gov bmc wg_board observability perf lens',
    llm='qwen3 qwen35 lfm2 llama gemma4 gptoss qwen35_moe gemma4_moe lfm2_moe',
    stream='autodecode chatkv dn_chunk dn_stage mtp qonce st16 stream tiled waits')

files = set(Path("tests").glob("test_*.py"))
groups = {k: [Path(f"tests/test_{n}.py") for n in v.split()] for k, v in parts.items()}
rest = sorted(files.difference(*groups.values()))
for i in range(4):
    groups[f'soft{i}'] = rest[i::4]
if not files or sorted(sum(groups.values(), [])) != sorted(files):
    sys.exit("Check repository root, missing or duplicate test files")

out = Path("build/study")
exclude = "tests/test_bcuwg_build.py::test_wg_clk133_constants_survive_synthesis"
if sys.argv[1:2] == ["--summary"]:
    from results import summarize
    sys.exit(summarize(out, groups, sys.argv[2:]))
if sys.argv[1:] == ["--list"]:
    for name, paths in groups.items():
        print(name, *paths)
    sys.exit()
if not files or not sys.argv[1:] or set(sys.argv[1:]) - groups.keys():
    sys.exit("Run from repository root. Select groups from --list.")
out.mkdir(exist_ok=True, parents=True)
# A shell can pass SIG_IGN to a background job. Restore normal delivery
# for the original foreground-wrapper tests, which signal their own group.
if signal.getsignal(signal.SIGINT) == signal.SIG_IGN:
    signal.signal(signal.SIGINT, signal.default_int_handler)
failed = False
for label in sys.argv[1:]:
    log, xml, status = (out / f"{label}.{ext}" for ext in ("log", "xml", "rc"))
    env = os.environ.copy()
    if label == "audit":
        tmp = (out / "tmp").resolve()
        tmp.mkdir(exist_ok=True)
        env["TMPDIR"] = str(tmp)
        if (out / "yosys").is_file():
            env["YOSYS"] = str((out / "yosys").resolve())
    cmd = [sys.executable, "-m", "pytest", "--runslow", "-v", "-rs", "--tb=short",
           "--durations=12", f"--deselect={exclude}", f"--junitxml={xml}", *groups[label]]
    print(label, log, flush=True)
    status.unlink(missing_ok=True)
    xml.unlink(missing_ok=True)
    with log.open("w") as f:
        rc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=env).returncode
    status.write_text(f"{rc}\n")
    print(label, "exit", rc, flush=True)
    failed |= rc != 0
sys.exit(int(failed))
