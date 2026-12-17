# 从源码重跑前端验证

以下路径相对于 openTPU 仓库根目录，在 Bash 中执行。产品基线为 `d84db557`。为取得本目录的复现脚本，应检出 `codex/opentpu-study` 上对应的研究提交。模型和测试均在本地运行。没有调用根目录默认的 `make`，它启动的是架构竞赛。

## 1. 环境和输入

本机 Ubuntu 26.04.1 x86-64，i7-10700K，16 个逻辑 CPU，约 62 GiB 内存。Python 3.14.4，G++ 15.2，Make 4.4.1，Node 22.22.1，Tcl 8.6.17，Verilator 5.054。仅用 CPU 版 PyTorch。本次从准备环境到并行回归结束约 13 小时。收尾时 `build/` 占 187 GiB，其中 `build/verilator/` 约 142 GiB，另有 `models/` 约 3.6 GiB。不同测试参数有独立产物，保留可避免重编。先看 `df -h .`。若在原机继续，可直接从第 3 节开始。

```bash
mkdir -p build/study
python3 -m venv build/venv
source build/venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.16.0+cpu torchvision==0.29.2+cpu
python -m pip install -r docs/study/requirements.txt -e .
python -m pip check
HF_HUB_DISABLE_XET=1 HF_HUB_DISABLE_TELEMETRY=1 python docs/study/checkpoints.py
```

[版本表](requirements.txt)来自本机 `pip freeze`，项目自身用可编辑安装。下载脚本[固定七个仓库的 revision](checkpoints.py)，只取数据文件。LFM2.5-230M、Qwen3-0.6B、Qwen3.5-0.8B 需要完整权重，其余四个目录只用于布局、程序编译或聊天模板验证，不能直接推理。权重约 3.6 GiB。先在干净的模型目录使用，避免与已有不同版本混放。Hugging Face CLI 首次试用时，多模式参数只取到了部分文件，改用 Python 的 `allow_patterns` 列表后补齐。下载中断时先重跑下载，部分测试只检查目录是否存在。

## 2. 仿真工具

已有 Verilator 5.054、带 slang 的 Yosys 0.71、`yosys-config` 和 Chrome 的机器，可直接用 PATH 中的工具。Yosys 只用于展开 RTL、复位状态仿真与读取 DSP48E1 仿真模型。跳过真正执行 `synth -top` 的用例。仓库中另有 ASIC 和 Vivado 脚本的字符串检查或 Tcl 模拟测试，不会启动物理实现。

本机使用上层 design-workflow 已有的 `eda` 容器，镜像 `hpretl/iic-osic-tools@sha256:bc8a36ad88a3c9a8edf24cb4fa97141aaa570e1243be50b28eb90f980498e380`。若容器已停止，仅启动现有实例。以下命令用于新的构建目录。

```bash
source ../../scripts/lib/podman-env.sh
pm start eda
../../bin/eda --sh 'verilator --version; yosys -V'
../../bin/eda --sh 'cp -r /foss/tools/verilator build/study/vl; mkdir -p build/study/share/xilinx; cp "$(yosys-config --datdir)/xilinx/cells_sim.v" build/study/share/xilinx/'
cat >build/study/yosys <<'SH'
#!/bin/bash
exec "$(git rev-parse --show-toplevel)/../../bin/eda" yosys "$@"
SH
cat >build/study/vl/bin/yosys-config <<'SH'
#!/bin/bash
[[ "$1" == --datdir ]] || exit 1
echo "$(git rev-parse --show-toplevel)/build/study/share"
SH
chmod +x build/study/yosys build/study/vl/bin/yosys-config
```

- 宿主机最初没有 Verilator。Ubuntu 包 5.032-1 通过浮点对照，却在 `otpu_mxu.sv:2457` 把数组 `mk` 和函数混淆。切换到 5.054 后，同一 RTL 成功构建。保留原设计。
- 容器中的 Make 模板要求 ccache 和 mold。直接复制后先报 `ccache: not found`，再报 `collect2: fatal error: cannot find ld`。执行行含 `-fuse-ld=mold`。[env.sh](env.sh) 清空默认 OBJCACHE 和 CFG_LDFLAGS_VERILATED，通常使用系统链接器。但双板主机脚本用例会重设 MAKEFLAGS，使用这个容器的工具副本时还要提供 mold。后续部分组启用了本地 ccache，缓存只影响编译时间。
- 容器与宿主机不共享 `/tmp`。回归脚本为 audit 组把 TMPDIR 设到共享仓库内，保证生成的 SV 和脚本两边都能读到。

```bash
(
  cd build/study
  apt-get download mold libmimalloc3 libtbb12
  for d in mold_*.deb libmimalloc3_*.deb libtbb12_*.deb; do dpkg-deb -x "$d" mold; done
  # ccache 可选
  apt-get download ccache libfmt10 libhiredis1.1.0
  for d in ccache*.deb libfmt10*.deb libhiredis*.deb; do dpkg-deb -x "$d" cache; done
)
```

Lens 的页面自测需要 Chrome。这里下载 Chrome for Testing 159.0.8154.107，只对本地生成的 HTML 运行，单独使用浏览器数据目录。

```bash
(
  cd build/study
  curl -fsSL https://storage.googleapis.com/chrome-for-testing-public/159.0.8154.107/linux64/chrome-linux64.zip -o chrome.zip
  echo '76051ef38b0273029d6593f9a6667e626dc7b7ae1651d036c62986782777bc6c  chrome.zip' | sha256sum -c -
  unzip -qo chrome.zip
  cat >vl/bin/google-chrome <<'SH'
#!/bin/bash
base=$(git rev-parse --show-toplevel)/build/study
exec "$base/chrome-linux64/chrome" --user-data-dir="$base/chrome-data" "$@"
SH
  chmod +x vl/bin/google-chrome
)
```

## 3. 先检查最短路径，再跑回归

```bash
cp docs/study/env.sh build/study/activate
source build/study/activate
verilator --version
python -m pytest -q tests/test_isa.py tests/test_fp.py::test_rtl_fp_bit_exact 'tests/test_rtl.py::test_mlp_rtl[1]'
PYTHONPATH=.:tests python docs/study/mlp_trace.py
python docs/study/regress.py --list
python -m pytest --collect-only -q --runslow --deselect=tests/test_bcuwg_build.py::test_wg_clk133_constants_survive_synthesis > build/study/collect.log
```

[Bend 2 复现说明](bend.md)包含编译成 C 的第二套模拟器及 Lean 复核。完成其工具准备后按下列分组运行。第一次执行较慢，`opentpu/rtlsim.py` 会按 RTL 内容、参数、版本与仿真选项缓存构建。不要同时运行同名组。可把不同组放在多个终端，留意 `-j 0` 的编译器本身会占用多核。本机第一批 audit、real、core 使用默认量化进程数，后续组设为 3。以下按串行写，便于中断时按组恢复。

```bash
source build/study/activate
python docs/study/regress.py audit core real
python docs/study/regress.py soft0 soft1 soft2 soft3
python docs/study/regress.py fp ram board llm stream
( source build/bend-tools/activate; PYTHONPATH=.:tests python docs/study/regress.py bend )
( source build/bend-tools/activate; PYTHONPATH=.:tests python docs/study/bend_vop.py )
```

[分组脚本](regress.py)对照 `tests/test_*.py` 检查分组无重复、无遗漏。每组执行 `--runslow`，只显式去掉 `tests/test_bcuwg_build.py::test_wg_clk133_constants_survive_synthesis`。每组的 `.log`、`.xml`、`.rc` 写入 `build/study/`，同名重跑会覆盖，先备份需要对照的结果。原始 Bend 运行直接使用 pytest，见其单独说明。查看日志末尾的跳过原因，退出码 0 仍可能有跳过。中断后仅重跑没有完整 XML 的组。复测个案可把日志中的 `tests/文件.py::函数[参数]` 用单引号包住传给 `python -m pytest --runslow -v`。

### 按用例核账

运行 `python docs/study/regress.py --summary`。它将 `collect.log` 中的前端清单与各组 JUnit 报告逐项对应，按组列出通过、失败、错误、预期失败、跳过和缺失，再列失败节点、跳过原因。组未写完 XML 时，全组暂计为缺失，实时进展看同名日志。存在缺失、失败、错误或节点归属不一致时返回非零。只在同一份源码、环境和输入的测试批次内比较，不要混用旧 XML。

单独复测时为 pytest 指定新的 `--junitxml` 路径，将复测 XML 依次追加到 `--summary` 后。只接受原报告中存在的节点，打印状态变化后再按最后一次结果计数。不会自动纳入冒烟或其他历史运行。例如本机核对复位和信号修复时执行了 `python docs/study/regress.py --summary build/study/reset-fixed.xml build/study/signals.xml`。

## 4. pytest 外的独立仿真

```bash
source build/study/activate
ulimit -c 0
export MEMCH_JOBS=2 HBMCH_JOBS=2 MEMCH_PAR=2 HBMCH_PAR=2
python -u tools/memch_test.py all
python -u tools/exp/hbmch_test.py all
bash rtl/exp/vpu_pump/run_tb.sh "$PWD/build/study/vpu"
bash rtl/exp/tmem_pump/run_tb.sh "$PWD/build/study/tmem"
bash rtl/exp/pump_us/run_vl.sh lint
bash rtl/exp/pump_us/run_vl.sh sim "$PWD/build/study/pump"
```

两套存储脚本包含故意改坏临时 RTL 副本的变异检查，靠是否检出错误判断，不能统计所有输出里的 FAIL 字样。后两个多配置脚本在仿真命令后写了 `|| true`，应分别核对每个配置日志里的 `TB_RESULT`。只能传专用构建目录，脚本会重建其中的同名子目录。
