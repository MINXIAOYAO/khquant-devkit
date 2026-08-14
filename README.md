# khquant-devkit

`khquant-devkit` 是 OSkhQuant 的独立二次开发项目，目标是为 AI Agent 提供稳定、结构化、可测试的调用接口。

## 第一阶段范围

第一阶段只建设跨平台能力：

- Strategy 静态校验；
- `.kh` JSON Config 校验；
- Backtest Result 结果文件解析。

这些能力应能在 macOS、Windows 和 Linux 上运行，不依赖 MiniQMT，不启动 OSkhQuant GUI，也不执行真实回测。

## 项目结构

```text
src/khquant_devkit/
├── validators/  # Strategy 与 Config 校验
├── results/     # 回测结果读取与解析
└── schemas/     # 公共数据结构与校验结果模型

tests/           # 跨平台单元测试与脱敏 fixtures
```

## 设计边界

- 不修改 OSkhQuant 源码；
- 不依赖 PyQt5 GUI；
- 第一阶段不导入 `khFrame.py` 或 `xtquant`；
- 不下载行情，不连接 MiniQMT；
- 不支持模拟盘或实盘交易；
- 对 Strategy 默认只做静态分析，不执行策略顶层代码。

## 后续方向

后续阶段将在 Windows + MiniQMT 环境中，通过独立适配器和 Worker 子进程接入真实回测，并保持本项目公共 API 的跨平台部分不变。
