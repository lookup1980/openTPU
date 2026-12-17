# 运行问题与复核记录

## 复位审计把组合别名当成了寄存器

**现象。** 在 Yosys 0.71 + slang 下，原 [reset_audit.py](../../tools/reset_audit.py) 把 `mem/otpu_tmem.sv:149 pa` 报为复位后 135 位中有 112 位未知，跨 small、card、pump、copy 和 wmx。原 audit 组 36 通过、1 失败。第 149 行是写请求的输入寄存器，[`pa`](../../rtl/mem/otpu_tmem.sv#L184) 却在组合逻辑中生成。

**定位。** `_regs.txt` 在优化前记录了 `$driver$u_slice.u_tmem.wi_addr[3][3]` 等分元素的名字。优化后的 JSON 中只有合并的 `u_slice.u_tmem.wi_addr`。检查器优先选能与驱动名完全匹配的网名，匹配不到时会选较短的公开网名。此处选到了 `u_slice.u_tmem.g_w1.pa`。将寄存器 Q 的位编号分别与两组网名相交，结果如下。

| 配置 | 属于 pa 的 Q 位 | 同时属于同实例 wi_addr 的 Q 位 |
|---|---:|---:|
| small | 36 | 36 |
| card | 22 | 22 |
| pump | 22 | 22 |
| copy | 33 | 33 |
| wmx | 22 | 22 |

**处理。** 起初尝试统一去掉所有驱动名末尾的数组下标。用相同五份 JSON 重放时，其他模块的归属也发生了变化，产生 23 个新报告和一条过期规则提示，因此放弃。最终只在发现分元素的 `wi_addr` 驱动、同实例 `g_w1.pa` 与 `wi_addr` 共用同一位编号时修正归属。原规则允许无效写地址保持未知，因为读出受已复位的有效位约束。没有把 `pa` 加入允许列表，也没有改变复位行为。

**复验。** 原文件 [test_reset_audit.py](../../tests/test_reset_audit.py) 4 项全部通过，570.13 秒。覆盖五种配置、TMEM 从未知状态启动及去掉复位的反例、两种 FPGA 初始化配置。此结果验证上述审计范围，不能据此断言所有数据寄存器都有复位。

在[复现环境](reproduce.md)下可用 `python docs/study/regress.py audit` 重跑。需重新定位时，在 pytest 清理临时目录前保留该用例的 JSON、同名 `_regs.txt` 和 `_mems.txt`。在其目录用下列方式核对，设置 PYTHONPATH 指向仓库根目录。

```python
from pathlib import Path
import json
from tools.reset_audit import FF

for p in sorted(Path(".").glob("*.json")):
    m = json.loads(p.read_text())["modules"]["otpu_xrst_top"]
    nets = m["netnames"]
    q = {b for c in m["cells"].values() if c["type"] in FF
         for b in c["connections"]["Q"] if isinstance(b, int)}
    pa = q.intersection(nets["u_slice.u_tmem.g_w1.pa"]["bits"])
    wi = q.intersection(nets["u_slice.u_tmem.wi_addr"]["bits"])
    print(p.stem, len(pa), len(pa & wi), len(pa - wi))
    del m, nets
```

## 其余问题索引

- [工具、链接器、检查点下载和临时目录](reproduce.md)。
- [Bend 的三个新增向量函数与默认配置不匹配](bend.md)。保留原始失败，单独验证支持的指令和拒绝路径。
- 原机没有配置 Git 提交身份。提交时单次指定 Codex 身份，没有修改全局 Git 配置。

## DDR 变异 8 漏检

[存储通道测试](../../tools/memch_test.py)在临时副本里把 `n_wdone` 改成命令和数据刚进入核心侧就计为完成，早于控制器确认。Verilator 5.054 上 `shared`、`shared21`、`shared22` 和 `default` 均未检出。原 RTL 的 86 个功能场景和 15 个性能场景均通过。

沿用共享流量 `+psh=40 +psp=40`，增加 `+seed=1`。原 RTL 通过，错误副本报告 `ERROR xdma: shared/split read byte 0: 00, expected 57`。将同一输入同时加入正常场景和第 8 号变异，不改被测 RTL 和判定规则。重跑 `MEMCH_PAR=2 python -u tools/memch_test.py func perf mut=8`，87 个功能、15 个性能场景通过，变异 8 显示 `MUTATION CAUGHT`，退出码 0。初次与复测日志分别为 `build/study/memch.log`、`memch-fixed.log`。更换 Verilator 时另设 `MEMCH_OUT`，该脚本的缓存键没有版本信息。

## 前台信号模拟

两个 `test_serve35x2` 用例在发出 SIGINT 后等了 60 秒。原 pytest 后台进程的 `/proc/<pid>/status` 中 `SigIgn` 为 `0000000001001006`，包含 SIGINT。该组由非交互 shell 用 `&` 启动，子进程继承了忽略信号的设置。单独用 `env --default-signal=INT,QUIT python -m pytest -v 'tests/test_serve35x2.py::test_serve35x2_stops_the_server_then_both_bringups[2]' tests/test_serve35x2.py::test_serve35x2_keeps_an_enclosing_otpu_lock` 前台复测，两项在 6.04 秒内通过。分组入口若发现 SIGINT 被忽略，先恢复 Python 的正常处理，不修改服务或测试超时。

## 双板主机脚本的链接器

存储和互连组首跑 376 通过、1 失败。[`test_two_boards_host_script_smoke`](../../tests/test_coll_x2.py#L236-L267) 把 MAKEFLAGS 设成 `OPT_FAST=-O0 OPT_SLOW=-O0` 控制内存，覆盖了从环境传入的链接选项。四切片双板模型编译成功，但 g++ 在 `-fuse-ld=mold` 下找不到链接器。此时还未执行 RTL。

在 `build/study/mold` 解包 Ubuntu 的 mold 2.40.4、libmimalloc3 和 libtbb12，按[环境脚本](env.sh)补 PATH 和 LD_LIBRARY_PATH，先以 g++ 链接空程序验证，再运行 `python -m pytest --runslow -v --junitxml=build/study/retry-x2.xml tests/test_coll_x2.py::test_two_boards_host_script_smoke`。原用例 343.55 秒通过，保留双编译进程、关闭优化、四个不同源的 gather 检查。

## 变异脚本与当前源码不同步

DDR 原版在第 23 号变异构建时中断。检查 43 个 DDR 和 58 个 HBM 变异的所有替换位置，发现 7 个变异已不能唯一匹配。保留了“必须恰好匹配一次”的检查，只更新在临时副本上注入错误的位置。

- DDR 23 的旧式子同时出现在 `wrdy` 和扇出副本 `we_c` 中。限定为 `wrdy <= !wrst && ...`，只让注册的 ready 忽略本拍写入。
- DDR 40、41 的旧指针 `wp_n/rp_n` 已移除。改为在当前 RO 分支中用更新前的指针覆盖对应的 wr 或 rv，分别模拟误收和误发。
- HBM 0–3 的原比较和计数器增加了 `i_nh`、`p_nh` 条件。保留这些条件，只按原意破坏对应的读写冲突判断或计数累加。

两套脚本的 `all` 都是先执行正常功能和性能，再执行变异。可用 `python tools/memch_test.py mut=$(seq -s, 23 42)` 和 `python tools/exp/hbmch_test.py mut` 单独补跑后半段。修改脚本后重新启动解释器，已在运行的进程仍使用载入时的匹配串。

## DDR 主机校准自测超时

在多组并发回归中，[原用例](../../tests/test_ddrcal.py#L143-L146)启动的 `ld_host.py selftest` 超过 120 秒，见 `soft2.log`。单独运行 `python -m pytest -v --tb=short --runslow --junitxml=build/study/retry-ddr.xml tests/test_ddrcal.py::test_ld_host_selftest`，55.08 秒通过。未改阈值。并发争用与这个现象相符，但没有做受控实验确认因果。重跑时优先单独运行这一项。

## 通过用例中的警告

主机和服务测试保留了 pytest 的警告。[写线程退出测试](../../tests/test_serve_store.py#L386-L400)主动在队列读取时抛出 SystemExit，pytest 报线程异常。[锁持有进程被杀测试](../../tests/test_host_runs.py#L415)在清理文件对象时出现 BrokenPipeError，锁丢失断言通过。另有 OpenAI 客户端和 torchvision 图像接口弃用提示。没有屏蔽警告或调整用例判定，细节见 `soft0.log`、`soft1.log` 和 `soft3.log`。

## macOS 专用的工作树传送测试

[原用例](../../tests/test_remote_test.py#L22)限定 Darwin，Linux 上按原条件保留跳过。补充检查使用 Ubuntu 的 bsdtar 3.8.5，直接调用用例函数，沿用它创建的临时工作树、本地 ssh 和 flock 替身。结果为 `Linux bsdtar smoke PASS`，覆盖未提交编辑、已删除文件清理与缓存保留。没有连接远程主机，此结果不能代替 macOS 实测。

```bash
source docs/study/env.sh
(
  cd build/study
  apt-get download libarchive-tools
  dpkg-deb -x libarchive-tools_*.deb archive
  ln -s bsdtar archive/usr/bin/tar
)
PATH="$PWD/build/study/archive/usr/bin:$PATH" PYTHONPATH=.:tests python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from test_remote_test import test_ships_its_own_tree_and_drops_what_it_no_longer_tracks
with TemporaryDirectory() as tmp:
    test_ships_its_own_tree_and_drops_what_it_no_longer_tracks(Path(tmp))
print("Linux bsdtar smoke PASS")
PY
```
