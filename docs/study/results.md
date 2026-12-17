# 本地前端验证结果

研究基线为 `d84db557`。全部数字来自本机运行。以下分清项目原始用例、修复后的复测和单独的研究例子。同一个 pytest 节点重跑不增加分母。运行指令和环境见[复现指南](reproduce.md)，问题与解决办法见[排查记录](issues.md)。

## pytest 结果

共收集 4,739 项，按范围排除 1 项实际执行综合的测试。13 组首轮有 4,686 项通过、6 项失败。修复复位审计后重跑整个文件，另对信号处理、mold 链接和 DDR 超时做针对性复测，5 项由失败转为通过。其余没有重复计数。下表按[分组清单](regress.py)合并复测。组别按文件划分，`soft` 组也包含板级和 RTL 验证。

| 组 | 入选 | 通过 | 失败 | 预期失败 | 跳过 | 备注 |
|---|---:|---:|---:|---:|---:|---|
| audit | 37 | 37 | 0 | 0 | 0 | 复位审计修复后复测整个文件 |
| core | 307 | 305 | 0 | 0 | 2 | PAIR 的矩阵尺寸不适用，64 GiB 配置中不存在 DRAM 之外的地址 |
| real | 44 | 44 | 0 | 0 | 0 | 三个真实检查点和双卡接口、RTL、错误恢复 |
| bend | 18 | 17 | 1 | 0 | 0 | [VOP 扩展能力和诊断不匹配](bend.md) |
| ram | 377 | 377 | 0 | 0 | 0 | DIMM、片上 RAM、技术库仿真模型及互连，补齐 mold 后复测双板脚本 |
| fp | 333 | 333 | 0 | 0 | 0 | 浮点、量化、DMA、向量操作、流式计算与指令缓存 |
| board | 420 | 419 | 0 | 1 | 0 | 板级功能、BMC、可观测性和性能。下文说明预期失败 |
| llm | 483 | 479 | 0 | 0 | 4 | 3 项没有可共享的键头，1 项没有关闭 RoPE 的层 |
| stream | 715 | 683 | 0 | 0 | 32 | 自动解码测试限制代表组合，其他模型 20 项、单模型检查 8 项、分段程序 4 项 |
| soft0 | 322 | 322 | 0 | 0 | 0 | 恢复 SIGINT 传递后复测两项 |
| soft1 | 720 | 714 | 0 | 0 | 6 | LFM2 逐 token 处理提示词 4 项，小型 Gemma 4 无状态快照 2 项 |
| soft2 | 401 | 400 | 0 | 0 | 1 | DDR 自测单独复测，macOS 专用脚本在 Linux 上跳过 |
| soft3 | 561 | 561 | 0 | 0 | 0 | 含模型配置、预填充、服务批处理和状态恢复 |
| **合计** | **4,738** | **4,691** | **1** | **1** | **45** | **错误 0，缺失 0** |

在本机查看原始结果用 `python docs/study/regress.py --summary`。合并复测用 `python docs/study/regress.py --summary build/study/{reset-fixed,signals,retry-x2,retry-ddr}.xml`。各组的 XML 保留首跑记录。

**45 项跳过**分为 32 项自动解码参数抽样、12 项模型或硬件配置不适用和 1 项 macOS 专属测试。没有因缺权重、仿真器、Bend、Lean 或浏览器而跳过。macOS 用例在 Linux 上另外做了[脚本行为检查](issues.md#macos-专用的工作树传送测试)。

**预期失败**是 [test_attention_decode_at_roofline](../../tests/test_perf.py#L46-L62) 中项目原有的严格 xfail。6 个查询头、1 个 KV 头、维度 128、上下文 2,048 时，MCOLS 为 8，默认 4 条结果通路要两拍才能送走 6 行结果。保持输入不变，以下两次 RTL 测量的理论周期下界都是 4,208。默认宽度效率为 **45.96%**，8 路为 **62.64%**，原断言要求大于 60%。这是相对于模拟 DRAM 带宽上限的效率。单跑三个参数组合也得到两项通过、一项预期失败。测量命令如下。

```bash
source docs/study/env.sh
python -m pytest --runslow -v -rxX --tb=short tests/test_perf.py::test_attention_decode_at_roofline
PYTHONPATH=.:tests python - <<'PY'
from test_perf import np, attn_args, design_config, profile, attention_decode
cfg = design_config()
for width in (cfg.MCOLS, None):
    a, _ = attn_args(np.random.default_rng(1), Hq=6, Hkv=1, d=128, T=2048, cap=2048, block=128)
    p = profile(attention_decode, cfg, uarch={"MXU_E": width} if width else None, **a)
    print("MXU_E", width or "default", p.roofline())
PY
```

## C 模型的范围

项目的整机功能参考是 [Python ISA 模拟器](../../opentpu/isasim.py)。仓库没有另附手写的整机 C 参考模型。本次运行了 [Bend 生成 C 并由 Clang 编译的模拟器](bend.md)，其原生接口在 [host.c](../../bend/host.c) 和 [srv.c](../../bend/srv.c)。它和 Python 参考模型的差分结果见上表 bend 组。

仓库另有 [LiteDRAM 自校准 C 固件](../../tools/litedram/selfcal_fw/)，[对应的 27 项测试](../../tests/test_selfcal.py)全部通过，计入 soft2。该路径在宿主机编译固件，通过 ctypes 将 CSR 访问接到模拟 PHY，和 Python 校准算法比对寄存器写入顺序、值与结果。它只覆盖校准子系统。

## 真实权重的板级 RTL 路径

[原始慢测](../../tests/test_models_on_board_rtl.py) **10/10 通过**。按模型取实际 prompt，前缀在 Python ISA 上执行，再将相同状态交给 RTL，对最后一个输入 token 各执行一步。先将 logits 视作 uint32 逐位比较，再比较每片 DRAM 的 `[0, image.nbytes)`。测试用 1 GiB 模拟 DRAM、FP4 层权重、int8 输出头，打开 PAIR、AXI 适配和程序引导装载。未接实板。

| 检查点 | 输入长度 | 检查路径 | MCOLS=2 | MCOLS=4 |
|---|---:|---|---|---|
| Qwen3-0.6B | 10 | 普通解码 | 通过 | 通过 |
| LFM2.5-230M | 10 | 普通解码 | 通过 | 通过 |
| LFM2.5-230M | 10 | 驻留程序 | 通过 | 通过 |
| Qwen3.5-0.8B | 5 | DSTEP 关闭 | 通过 | 通过 |
| Qwen3.5-0.8B | 5 | DSTEP 打开 | 通过 | 通过 |

这些用例说明指定配置在该步的结果和状态一致，不能推出整段提示词都在 RTL 上运行过，或推断实板速度。逐项证据在 `build/study/real.log`，可用 `python -m pytest --runslow -v tests/test_models_on_board_rtl.py` 单独复现。

### 双卡四切片

- [Qwen3-0.6B 全层 RTL](../../tests/test_cards.py#L262-L306)通过。两张模拟卡各有两个切片，使用 `bcu1525-x2:st16`、每片 1 GiB、BHW 关闭、int8 权重、驻留程序。依次输入 `[151644, 872, 198]`，逐步对照四切片 ISA 的 logits 位模式、argmax、指令数和集合通信序号增量。再由设备生成 3 个 token，对比输出序列、指令数和通信增量。另一个 [ISA 双卡传输用例](../../tests/test_cards.py#L580-L623)用 10 个输入、生成 6 个 token，走的是 IsaCards。
- [四行批处理](../../tests/test_batch35.py#L386-L408)使用小模型，st16 和 wmx 两种 RTL 均通过。把四行起始位置设为 254、510、766 和 10，执行五步，中途两次只选部分槽位。逐行与单序列 ISA 贪心结果比较，同时检查位置与程序复用。这两项属于 soft1。
- 在[环境](reproduce.md)下以 `python -m pytest --runslow -v -s tests/test_cards.py::test_cards_rtl_qwen3_0_6b tests/test_batch35.py::test_four_rows_over_slots_on_x2_rtl` 重跑。需已设置 `OTPU_X2_QWEN3`。本次三项分别用时 14,407.52、17,946.61 和 13,485.72 秒，含构建、并发等待和仿真。不能用这些时间推算硬件吞吐量。

## 独立检查

这些脚本在 pytest 之外统计。变异是临时加入的错误，预期测试应能发现。将故意产生的 FAIL、ABORT 或仿真超时计为检出时，须确认它出现在变异段。

| 入口 | 观察结果 | 本地证据（位于 build/study） |
|---|---|---|
| [DDR 通道](../../tools/memch_test.py) | 修正后从头运行 all，87 个功能场景和 15 个性能场景均通过，脚本退出 0。43 个变异检出 42 个，1 个为已知漏检 | `memch-all.log`、`memch-all.rc` |
| [HBM 通道](../../tools/exp/hbmch_test.py) | 修正后从头运行 all，401 个功能场景和 25 个性能场景均通过，脚本退出 0。58 个变异检出 56 个，2 个为原脚本明确允许的已知漏检 | `hbmch-fixed.log`、`hbmch-fixed.rc` |
| [VPU 倍频实验](../../rtl/exp/vpu_pump/run_tb.sh) | 15,068 个有效周期，三种实现逐位一致，延迟分别为 4、7、6 个有效核心周期 | `vpu.log` |
| [TMEM 倍频实验](../../rtl/exp/tmem_pump/run_tb.sh) | 11 个配置各 200,000 周期，每一项 TB_RESULT PASS 且 0 mismatches | `tmem.log` |
| [打包 MXU 倍频实验](../../rtl/exp/pump_us/run_vl.sh) | LINT OK。n1、n1w8、n1i4、n1h、n1b、n1hb、n2、n8 共 8 份 TB_RESULT PASS | `pump-lint.log`、`pump.log` |

DDR 的漏检发生在取消复位保持断言后。XDMA 不等输出寄存器里的命令完成就解除保持，写响应可提前一拍，测试端此时已发完数据，观察不到差异。另一个容易误读的结果是最后的变异 42。它故意在写响应路由 FIFO 已满时仍接受写地址，两个场景都在 testbench 内报 `TIMEOUT acc done 11 xdma done 0`，说明仿真检出了停滞。进程没有触发宿主机的 3,600 秒超时。

HBM 两个已知漏检分别是核心复位时仍向核心交付本应丢弃的返回读数据，以及 RHB 模式下在保持期就开始传送低半拍。它们是验证覆盖边界，不能把脚本成功解释成所有变异都被抓到。性能检查是在 RTL 存储模型中按流量门槛判断。
