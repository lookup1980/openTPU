# openTPU 前端研究笔记

基线 `d84db55712aba0d40811d7762cb052f05d55b7e5`，分支 `codex/opentpu-study`。这里记录本地模型和 RTL 验证，以及对已有产品与开发历史的研究。未启动综合、布局布线、位流生成或实板操作。

## 进度与恢复

- 已用 Python ISA 参考模型和 Verilator 5.054 通过浮点及单切片 MLP 冒烟。Bend 2 的 C 编译路径单独核查。
- [AI 开发方法](ai-development.md)从提交、候选补丁和原有日志分析。本次没有运行竞赛。
- [产品架构](architecture.md)以单切片的 SwiGLU 为例，追踪指令与数据，比较不同目标。
- 已核实的[前端结果](results.md)、[Bend 对照](bend.md)、[复现指南](reproduce.md)和[问题记录](issues.md)已落盘，其余回归继续中。原始输出在本地 `build/study/`，不提交权重、虚拟环境、编译缓存和整份日志。
- 收集 4,739 项，排除仅有的真实综合项 `tests/test_bcuwg_build.py::test_wg_clk133_constants_survive_synthesis`。其余包括 `--runslow`，按测试文件分组，保留 pytest 的跳过和失败结果。
- [依赖版本](requirements.txt)与[固定版本的测试模型下载脚本](checkpoints.py)可用于重建。三个小模型含真实权重，其余只取用例需要的配置或模板。不要把只含元数据的目录当成完整模型。
