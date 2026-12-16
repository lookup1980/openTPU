# Bend 生成的 C 程序与 Python 模拟器对照

在 Linux x86-64 上运行提交 `d84db557` 的 [原始测试](../../tests/test_bend.py)，**17 项通过、1 项失败、0 项跳过**。唯一失败的是 `test_vop_vectors`。在默认配置下，两端都拒绝执行 SIGMOID，但给出的原因不同。原用例和模拟器均未修改。完整记录保存在本机 `build/study/bend.log` 和 `build/study/bend.xml`。

## 失败发生在哪一步

[原说明](../bend.md) 记录的是 2026-10-23 的 20 个 VOP 函数。后续提交 `ff0b3e2b` 在 [VFUNCS](../../opentpu/isa.py#L56-L65) 加入了编号 21 至 23。原测试按函数编号遍历整张表，要求每条程序都执行成功且状态一致，但构造的 [Config](../../opentpu/isasim.py#L101-L109) 默认关闭了 VSIG 和 VMAC。

1. 测到第一个 SIGMOID 时，[Python 模拟器](../../opentpu/isasim.py#L1190-L1192) 识别该函数，报 `Config.VSIG off`。
2. [Bend 分派代码](../../bend/sim.bend#L689-L700) 没有这三个函数。它设置错误标志，随后 [vop.err](../../bend/sim.bend#L1108-L1121) 返回错误码 33，驱动将其解释为 `VOP: bad func`。
3. [差分检查](../../tests/bend_shadow.py#L93-L106) 发现错误类别不同，抛出异常。原用例在这里停止，未执行余下的 SILU 和 MAC。即使令报错文本相同，原用例最后仍要求 `seen == {"same"}`。

[补充脚本](bend_vop.py) 复用原测试的种子、`words` 和 `both`。它先比较默认支持的函数，再分别捕获并核对禁用函数在两端的完整错误消息及 Bend 的错误码与切片编号。实际结果见 `build/study/bend-vop.log`。

| 函数 | 运行数 | 实测 |
|---|---:|---|
| 0–6、8–20 | 80 | 寄存器、TMEM、DRAM、ACT 存储及指令、停顿、重启计数均相同 |
| 21 SIGMOID、22 SILU | 8 | Python 报 VSIG 关闭，Bend 报 33 |
| 23 MAC | 4 | Python 报 VMAC 关闭，Bend 报 33 |

每个函数按 FULL、ROW、COL、SCALAR 循环四轮。与原测试一样，OUTER 固定编码为 ROW，ARGMAX 固定为 FULL，四轮使用不同随机输入。MAC 开启后只允许 COL 或 SCALAR。本次 12 次拒绝仅验证默认配置下的诊断差异，不能推断三项扩展运算的数值正确性。后续可将默认支持的运算与禁用能力的报错拆成两组测试。要验证启用后的行为，还需在 Bend 中实现相应能力。

## 哪些代码真正运行了

- [Bend 驱动](../../opentpu/bend_sim.py#L73-L82) 调用 `bend -o`，由 Clang 编译生成的 C。[server.bend](../../bend/server.bend) 接收程序，[srv.c](../../bend/srv.c) 通过两条管道搬运数据。常驻进程是 `build/otpu_bend`。本地另保留一份可阅读的 `build/bend-tools/server.c`，可搜索 `srv_io_run` 查看输入输出接口。
- `build/fpvec` 对照 16 种操作各 4,096 个输入，共 65,536 组。`build/cachesim_bend` 对照 12 轮随机轨迹、5 种缓存策略的逐 token 未命中数。原文件还覆盖 4 组串并行 MXU 及 WAITW 主机交互。
- `build/study/bend-original.jsonl` 依次记录 80 次 VOP 一致、1 次诊断差异和 300 个随机 STREAM 程序。STREAM 中有 227 个程序结束状态相同，另有 73 个在两端触发匹配的错误。测试会故意生成非法描述符，双方匹配的错误也符合预期。
- 三组证明文件和五个模块通过 Bend 检查。只有字级证明额外执行 Lean 构建的 BendTT 内核复核。这里的差分验证限于已运行的输入，未证明两个模拟器在所有程序上等价，也未复测模型速度。

## 本机复现

在仓库根目录执行。工具脚本先加载 `build/study/activate`，再把 HOME 临时指向仓库内的缓存目录，因此建议使用子 shell。原测试会因上述差异返回 1，补充检查可单独运行。

```bash
(
  source build/bend-tools/activate
  export PYTHONPATH=.:tests
  export OTPU_BEND_LOG="$PWD/build/study/bend-replay.jsonl"
  : > "$OTPU_BEND_LOG"
  python -m pytest -v -rs --durations=5 --junitxml=build/study/bend.xml tests/test_bend.py
)
(
  source build/bend-tools/activate
  PYTHONPATH=.:tests python docs/study/bend_vop.py
  "$OTPU_BEND" bend/server.bend -o build/bend-tools/server.c
)
```

## 从空工具目录准备依赖

本机为 Ubuntu 26.04，Python 3.14.4，NumPy 2.5.5，pytest 9.2.0。Bend 的 C 接口依赖特定运行时的数组布局，版本按仓库锁定。下列命令从 [Bend 2.0.38](https://github.com/bendlang/bend/releases/tag/v2.0.38) 和 [Lean 4.34.0](https://github.com/leanprover/lean4/releases/tag/v4.34.0) 官方发行页下载并验证 SHA-256。只在仓库内解压，无需运行远程安装脚本。需要 `zstd`、系统链接器和 C 开发环境。本机已有 `libllvm21`、`libclang-cpp21`，缺少 Clang 命令和头文件，故额外提取两个 Ubuntu 包。

```bash
(
  set -e
  mkdir -p build/bend-tools/home build/study
  cd build/bend-tools
  curl -fsSL https://github.com/bendlang/bend/releases/download/v2.0.38/bend-2.0.38-linux-x64.tar.gz -o bend.tar.gz
  echo 'f19d088b079c9e1a8834ecd153b7d58c11a5f8f9ab1bdb78dbc96a6bf49aaa81  bend.tar.gz' | sha256sum -c -
  tar -xzf bend.tar.gz
  curl -fsSL https://github.com/leanprover/lean4/releases/download/v4.34.0/lean-4.34.0-linux.tar.zst -o lean.tar.zst
  echo 'caaa98356098c85dc0fcbbd28e1ec66f39eb6551829972b752ff20e1286b646b  lean.tar.zst' | sha256sum -c -
  tar --zstd -xf lean.tar.zst
  apt-get download clang-21 libclang-common-21-dev
  for deb in clang-21_*.deb libclang-common-21-dev_*.deb; do dpkg-deb -x "$deb" clang; done
)
```

下面的命令重建本地激活脚本，使用已配置好的项目 Python 环境。若没有 `build/study/activate`，请先激活安装了本项目、NumPy 和 pytest 的 Python 环境。首次执行 `--verdict` 会编译并缓存 BendTT。首次未将 Lean 放进 PATH 时，原测试为 16 通过、1 失败、1 跳过，详见 `build/study/bend-first.log`。

```bash
cat > build/bend-tools/activate <<'EOF'
if [ -f build/study/activate ]; then source build/study/activate; fi
export BEND_NO_TELEMETRY=1 BEND_HOME="$PWD/build/bend-tools/bend"
export OTPU_BEND="$BEND_HOME/bin/bend" OTPU_BEND_THREADS=4
export HOME="$PWD/build/bend-tools/home"
export PATH="$PWD/build/bend-tools/clang/usr/lib/llvm-21/bin:$PATH:$PWD/build/bend-tools/lean-4.34.0-linux/bin"
unset OTPU_BEND_BIN
EOF
```
