# 本地前端验证结果

研究基线为 `d84db557`。全部数字来自本机运行。以下分清项目原始用例、修复后的复测和单独的研究例子。同一个 pytest 节点重跑不增加分母。运行指令和环境见[复现指南](reproduce.md)，问题与解决办法见[排查记录](issues.md)。

## pytest 已完成的分组

下表按 [分组清单](regress.py)合并复测。组别由文件划分，`soft` 组也包含板级和 RTL 验证。未完成的组暂不计入。

| 组 | 入选 | 通过 | 失败 | 跳过 | 备注 |
|---|---:|---:|---:|---:|---|
| audit | 37 | 37 | 0 | 0 | 复位审计修复后复测整个文件 |
| core | 307 | 305 | 0 | 2 | PAIR 的矩阵尺寸不适用，64 GiB 配置中不存在 DRAM 之外的地址 |
| bend | 18 | 17 | 1 | 0 | [VOP 扩展能力和诊断不匹配](bend.md) |
| ram | 377 | 377 | 0 | 0 | DIMM、片上 RAM、技术库仿真模型及互连，补齐 mold 后复测双板脚本 |
| fp | 333 | 333 | 0 | 0 | 浮点、量化、DMA、向量操作、流式计算与指令缓存 |
| soft0 | 322 | 322 | 0 | 0 | 恢复 SIGINT 传递后复测两项 |
| soft2 | 401 | 400 | 0 | 1 | DDR 自测单独复测，macOS 专用脚本在 Linux 上跳过 |
| soft3 | 561 | 561 | 0 | 0 | 含模型配置、预填充、服务批处理和状态恢复 |

在本机查看原始结果用 `python docs/study/regress.py --summary`。合并复测用 `python docs/study/regress.py --summary build/study/{reset-fixed,signals,retry-x2,retry-ddr}.xml`。各组的 XML 保留首跑记录。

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
