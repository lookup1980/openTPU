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
