# khquant-devkit 第一阶段开发总结

> 项目路径：/Users/zhuqimin/Documents/khquant-devkit  
> 总结日期：2026-08-08  
> 阶段目标：在不依赖、不连接、不修改 OSkhQuant 的前提下，建立可供 AI Agent 使用的跨平台静态校验与回测结果解析基础。

## 一、阶段结论

khquant-devkit 第一阶段已完成预定的三类跨平台能力：

1. Strategy Python 文件静态校验；
2. khQuant .kh JSON 配置校验；
3. khQuant backtest_results 结果目录解析。

项目已经形成统一的数据返回结构，所有核心功能仅依赖 Python 标准库，可以在 macOS、Windows 和 Linux 上运行。当前实现不会导入 OSkhQuant，不会连接 MiniQMT，不会下载行情，不会导入或执行策略，也不会发起回测。

完整测试集共 47 项，全部通过。

## 二、已完成模块

当前主要结构如下：

~~~text
khquant-devkit/
├── src/
│   └── khquant_devkit/
│       ├── __init__.py
│       ├── schemas/
│       │   ├── __init__.py
│       │   └── models.py
│       ├── validators/
│       │   ├── __init__.py
│       │   ├── strategy_validator.py
│       │   └── config_validator.py
│       └── results/
│           ├── __init__.py
│           └── parser.py
├── tests/
│   ├── test_schemas.py
│   ├── test_strategy_validator.py
│   ├── test_config_validator.py
│   └── test_result_parser.py
├── docs/
│   └── phase1_summary.md
├── README.md
└── pyproject.toml
~~~

### 2.1 schemas

位置：

~~~text
src/khquant_devkit/schemas/models.py
~~~

已完成三个公共模型。

#### ErrorInfo

用途：统一表达可被 Agent、CLI 或 Worker 消费的结构化错误。

字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| error_type | str | 稳定的错误分类，如 MissingFunction |
| message | str | 面向调用方的错误说明 |
| traceback | Optional[str] | 可选异常堆栈 |

支持从 Python 异常构造 ErrorInfo，并可选择是否保留 traceback。

#### ValidationResult

用途：统一 Strategy 和 Config 校验器的返回值。

字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| valid | bool | 是否通过校验 |
| errors | List[ErrorInfo] | 阻止通过的结构化错误 |
| warnings | List[str] | 不阻止通过的风险提示 |
| details | Dict[str, Any] | 文件、函数、字段等扩展详情 |

约束：

- valid 为 True 时不能包含 errors；
- failure 工厂必须至少接收一个 ErrorInfo；
- 所有列表和字典使用独立默认值；
- 支持 to_dict 和 to_json。

#### BacktestSummary

用途：统一回测结果解析器的返回值。

字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| status | str | success、partial 或 failed |
| result_dir | Optional[str] | 结果目录绝对路径 |
| metrics | Dict[str, Any] | 汇总指标、配置和统计信息 |
| trade_count | int | trades.csv 的记录数 |
| date_range | Dict[str, Optional[str]] | start、end 日期 |
| warnings | List[str] | 缺失或异常文件提示 |

状态含义：

- success：四个目标 CSV 均可读取，核心数据完整；
- partial：部分文件缺失、不可读或核心内容为空；
- failed：结果路径无效，或没有任何可读取的支持文件。

### 2.2 Strategy Validator

位置：

~~~text
src/khquant_devkit/validators/strategy_validator.py
~~~

功能：

- 检查输入路径是否合法；
- 检查文件是否存在且为普通文件；
- 使用 tokenize.open 识别 Python 源文件编码；
- 使用 ast.parse 检查 Python 语法；
- 检查模块顶层是否包含 init；
- 检查模块顶层是否包含 khHandlebar；
- 同时收集多个缺失函数错误；
- 不把嵌套函数或类方法误判为生命周期函数；
- 对重复定义的必需函数发出警告；
- 对异步生命周期函数发出兼容性警告；
- 返回函数名称、行号、同步或异步属性等 details。

安全边界：

- 不使用 importlib；
- 不导入策略模块；
- 不执行模块顶层代码；
- 不调用 init 或 khHandlebar；
- 不连接 OSkhQuant 或 MiniQMT。

### 2.3 Config Validator

位置：

~~~text
src/khquant_devkit/validators/config_validator.py
~~~

功能：

- 检查 .kh 路径是否存在且为文件；
- 支持 UTF-8 和 UTF-8 BOM；
- 检查 JSON 语法并返回错误行列；
- 要求 JSON 根节点为对象；
- 检查必要字段及字段类型；
- 严格校验 YYYYMMDD 日期格式；
- 校验真实日历日期；
- 校验开始日期不晚于结束日期；
- 校验股票池非空；
- 校验 A 股代码格式；
- 校验 data.fields 为非空字符串列表；
- 检查 strategy_file 是否存在且为普通文件；
- 相对 strategy_file 按 .kh 文件所在目录解析；
- 对非 .kh 文件、非 .py 策略和非 backtest 模式发出警告。

第一版必要字段：

~~~text
run_mode
strategy_file
data
data.kline_period
data.fields
data.stock_list
data.dividend_type
backtest
backtest.start_time
backtest.end_time
backtest.init_capital
backtest.benchmark
~~~

股票代码格式：

~~~text
000001.SZ
600000.SH
430001.BJ
~~~

安全边界：

- 只读取 JSON；
- 只检查 strategy_file 路径；
- 不导入 strategy_file；
- 不复用或导入 khFrame；
- 不运行回测。

### 2.4 Backtest Result Parser

位置：

~~~text
src/khquant_devkit/results/parser.py
~~~

支持读取：

~~~text
summary.csv
trades.csv
daily_stats.csv
config.csv
~~~

功能：

- 使用标准库 csv 读取 UTF-8 BOM 文件；
- 将整数和浮点数字符串转换为 Python 数值；
- 将 summary.csv 第一行展开到 metrics；
- 将 config.csv 第一行保存到 metrics["config"]；
- 将 daily_stats.csv 行数保存为 daily_stats_count；
- 以 trades.csv 数据行数计算 trade_count；
- 从 daily_stats.csv 的 date 列计算实际日期范围；
- 无有效每日日期时回退到 config.csv 的 start_time 和 end_time；
- 对缺失、空、无法解码或无法解析的文件产生 warnings；
- 多行 summary.csv 或 config.csv 使用第一行并发出警告；
- 返回可直接 JSON 序列化的 BacktestSummary。

安全边界：

- 不依赖 Pandas；
- 不导入 OSkhQuant；
- 不读取策略文件；
- 不执行策略；
- 不连接行情或交易接口。

## 三、输入输出接口

### 3.1 Strategy 校验

导入：

~~~python
from khquant_devkit.validators import validate_strategy
~~~

接口：

~~~python
validate_strategy(strategy_path) -> ValidationResult
~~~

输入：

- str；
- pathlib.Path；
- os.PathLike。

输出示例：

~~~python
ValidationResult(
    valid=False,
    errors=[
        ErrorInfo(
            error_type="MissingFunction",
            message="Required top-level function 'khHandlebar' was not found.",
        )
    ],
    warnings=[],
    details={
        "path": "/absolute/path/strategy.py",
        "functions": [...],
        "required_functions": {
            "init": True,
            "khHandlebar": False,
        },
    },
)
~~~

### 3.2 Config 校验

导入：

~~~python
from khquant_devkit.validators import validate_config
~~~

接口：

~~~python
validate_config(config_path) -> ValidationResult
~~~

输入：

- khQuant .kh JSON 配置文件路径；
- 支持 str、pathlib.Path 和 os.PathLike。

输出示例：

~~~python
ValidationResult(
    valid=False,
    errors=[
        ErrorInfo(
            error_type="StrategyFileNotFound",
            message="Strategy file does not exist: ...",
        )
    ],
    warnings=[],
    details={
        "path": "/absolute/path/strategy.kh",
        "required_fields": [...],
        "missing_fields": [],
        "invalid_fields": ["strategy_file"],
        "strategy_file": {
            "configured": "strategy.py",
            "resolved": "/absolute/path/strategy.py",
            "exists": False,
        },
    },
)
~~~

### 3.3 回测结果解析

导入：

~~~python
from khquant_devkit.results import parse_backtest_result
~~~

接口：

~~~python
parse_backtest_result(result_dir) -> BacktestSummary
~~~

输入：

- 单次回测结果目录；
- 不是 backtest_results 总目录；
- 支持 str、pathlib.Path 和 os.PathLike。

输出示例：

~~~python
BacktestSummary(
    status="success",
    result_dir="/absolute/path/backtest_results/run_xxx",
    metrics={
        "init_capital": 1000000,
        "final_capital": 1125000.5,
        "total_return": 12.5,
        "annual_return": 15.75,
        "max_drawdown": 4.2,
        "trade_days": 200,
        "daily_stats_count": 200,
        "config": {
            "start_time": 20250101,
            "end_time": 20250630,
            "benchmark": "sh.000300",
        },
    },
    trade_count=12,
    date_range={
        "start": "2025-01-02",
        "end": "2025-06-30",
    },
    warnings=[],
)
~~~

## 四、测试覆盖情况

### 4.1 当前结果

运行命令：

~~~bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src .venv/bin/pytest -q -p no:cacheprovider
~~~

结果：

~~~text
47 passed
~~~

### 4.2 测试分布

| 测试文件 | 数量 | 覆盖重点 |
|---|---:|---|
| test_schemas.py | 10 | 工厂方法、默认值隔离、异常转换、JSON 序列化、状态约束 |
| test_strategy_validator.py | 11 | 文件、语法、函数存在性、嵌套函数、重复和异步定义、不执行顶层代码 |
| test_config_validator.py | 15 | 文件、JSON、字段、类型、日期、股票代码、策略路径、BOM |
| test_result_parser.py | 11 | 完整结果、缺失文件、空交易、日期回退、编码错误、多行文件、序列化 |
| 合计 | 47 | 第一阶段全部公共能力 |

### 4.3 已验证的关键安全性质

- 含有模块顶层 raise RuntimeError 的策略可以完成静态校验，证明策略未执行；
- Config Validator 只验证 strategy_file 路径，不导入该文件；
- Result Parser 只读取四类 CSV；
- 测试不需要 OSkhQuant、xtquant、PyQt5、Pandas 或 MiniQMT；
- OSkhQuant 工作区保持未修改。

## 五、当前限制

### 5.1 Strategy Validator

- 只检查 init 和 khHandlebar 是否为模块顶层函数；
- 尚未严格校验参数签名；
- 尚未分析返回值是否为交易信号列表；
- 尚未检查信号字段 code、action、price、volume；
- 尚未检查危险导入、网络访问、子进程、删除文件等行为；
- 尚未分析未来函数、前视偏差或数据泄漏；
- 异步生命周期函数目前只警告，不判定为错误；
- 静态语法结果取决于运行校验器的 Python 版本。

### 5.2 Config Validator

- 必要字段集合以 OSkhQuant v2.1.4 为基线；
- 股票池只接受 6 位数字加 SH、SZ 或 BJ 后缀；
- 尚未校验 benchmark 的多种代码格式；
- 尚未校验 kline_period、dividend_type、fields 的合法枚举；
- 尚未校验交易成本、滑点、trigger、market_callback 和 risk；
- 尚未自动迁移旧版本配置；
- strategy_file 仅检查存在性，不联动 Strategy Validator；
- Windows 绝对路径在 Mac 上会被正确判定为本机不存在，但尚未提供跨平台路径映射。

### 5.3 Result Parser

- 只支持 summary.csv、trades.csv、daily_stats.csv 和 config.csv；
- 尚未读取 benchmark.csv；
- 尚未读取策略快照或 full_*.kh；
- 不重新计算收益率、年化收益和最大回撤；
- 不核对 summary.csv 与 daily_stats.csv 的指标差异；
- trade_count 是 CSV 数据行数，不区分委托、成交、买入和卖出；
- metrics 中的 config 仍是配置快照，不是独立 Schema；
- 当前一次性将 CSV 读入内存，不适合超大结果文件；
- 失败原因通过 warnings 表达，BacktestSummary 尚无 errors 字段。

### 5.4 工程能力

- 尚无正式 CLI；
- 尚无 Windows Worker；
- 尚无任务取消、超时或进度事件；
- 尚无 OSkhQuant 版本适配器；
- 尚无真实 MiniQMT 集成测试；
- 尚无远程 Windows 节点协议；
- 尚未发布为可安装软件包。

## 六、第二阶段 Windows Worker 设计建议

### 6.1 第二阶段目标

在不修改 OSkhQuant 源码的前提下，通过独立 Windows 子进程调用 OSkhQuant v2.1.4 回测框架，并把日志、进度、完成状态和结果目录转换为稳定的结构化接口。

第一阶段模块保持纯跨平台。Windows 专属代码必须隔离，避免 Mac 在导入 khquant_devkit 时触发 xtquant 或 PyQt5 导入。

### 6.2 推荐目录

~~~text
src/khquant_devkit/
├── environment/
│   ├── __init__.py
│   └── inspector.py
├── workers/
│   ├── __init__.py
│   ├── protocol.py
│   ├── client.py
│   └── windows_worker.py
├── adapters/
│   ├── __init__.py
│   ├── base.py
│   └── oskhquant_v214.py
└── schemas/
    ├── models.py
    └── worker_models.py
~~~

模块职责：

| 模块 | 职责 |
|---|---|
| environment.inspector | 检查 Windows、Python、xtquant、MiniQMT、userdata_mini、OSkhQuant 版本 |
| workers.protocol | 定义 JSON Lines 事件类型和字段 |
| workers.client | 启动、监控、取消 Worker 子进程 |
| workers.windows_worker | 在隔离进程内导入并调用 OSkhQuant |
| adapters.base | 定义版本适配器协议 |
| adapters.oskhquant_v214 | 封装 v2.1.4 的导入、Callback 和结果定位 |
| worker_models | BacktestRequest、WorkerEvent、WorkerResult |

### 6.3 建议公共模型

#### BacktestRequest

~~~python
@dataclass
class BacktestRequest:
    project_root: str
    strategy_path: str
    config_path: str
    output_root: str
    timeout_seconds: Optional[int] = None
~~~

#### WorkerEvent

~~~python
@dataclass
class WorkerEvent:
    event_type: str
    timestamp: str
    payload: Dict[str, Any]
~~~

event_type 建议限定：

~~~text
started
log
progress
warning
error
completed
cancelled
~~~

#### WorkerResult

~~~python
@dataclass
class WorkerResult:
    status: str
    exit_code: Optional[int]
    result_dir: Optional[str]
    summary: Optional[BacktestSummary]
    errors: List[ErrorInfo]
    warnings: List[str]
    runtime_seconds: float
~~~

### 6.4 JSON Lines 协议

父进程与 Worker 通过标准输出传递 JSON Lines，普通日志不得混入标准输出。

示例：

~~~json
{"event_type":"started","payload":{"run_id":"run-001"}}
{"event_type":"log","payload":{"level":"INFO","message":"开始回测"}}
{"event_type":"progress","payload":{"value":37}}
{"event_type":"completed","payload":{"result_dir":"D:\\runs\\run-001"}}
~~~

约定：

- 标准输出只写协议事件；
- 调试日志写标准错误；
- 每行必须是独立 JSON 对象；
- 所有事件带 run_id 和时间；
- completed、error、cancelled 为终止事件；
- 父进程遇到非法 JSON 行时记录协议错误，但继续收集标准错误。

### 6.5 Worker 执行流程

~~~text
接收 BacktestRequest
  → 校验平台必须为 Windows
  → 校验 OSkhQuant 根目录和版本
  → 校验 xtquant 和 MiniQMT 环境
  → 调用第一阶段 Strategy Validator
  → 调用第一阶段 Config Validator
  → 创建独立输出目录
  → 固定 Worker 当前工作目录
  → 延迟导入 OSkhQuant 适配器
  → 构造非 GUI Callback
  → 启动 KhQuantFramework
  → 输出日志和进度事件
  → 定位本次生成的结果目录
  → 调用 parse_backtest_result
  → 返回 WorkerResult
~~~

### 6.6 OSkhQuant v2.1.4 适配器

适配器只在 Windows Worker 内导入：

~~~python
from khFrame import KhQuantFramework
~~~

适配器需要解决：

1. OSkhQuant 根目录不属于正式 Python 包；
2. khFrame 导入时依赖 xtquant 和 PyQt5；
3. KhQuantFramework.run 同步阻塞；
4. 无 Callback 时运行状态可能无法正确结束；
5. 回测结果目录依赖进程当前工作目录；
6. run 不直接返回结果目录；
7. 日志和进度依赖 callback.gui；
8. 完成通知可能重复，需要幂等处理。

建议构造最小 Callback 兼容层：

~~~text
callback.gui.log_message
callback.gui.progress_signal.emit
callback.gui.on_strategy_finished
callback.on_stock_order
callback.on_stock_trade
callback.on_stock_position
callback.on_stock_asset
callback.on_order_error
~~~

### 6.7 结果目录定位

不要简单选择 backtest_results 中修改时间最新的目录。

推荐：

1. 为每次任务创建唯一 output_root/run_id；
2. Worker 将当前工作目录固定到 run_id 目录；
3. 运行前记录 backtest_results 子目录集合；
4. 运行后计算新增目录差集；
5. 仅允许一个新增结果目录；
6. 调用第一阶段 Result Parser 验证；
7. 将绝对 result_dir 返回给父进程。

### 6.8 超时与取消

父进程启动 Worker 时必须保留进程句柄。

取消顺序：

1. 发送取消事件；
2. 调用适配器 stop；
3. 等待有限宽限时间；
4. 仍未退出时终止 Worker 子进程；
5. 标记 cancelled；
6. 保留日志和已生成的部分结果；
7. 不删除用户策略和配置。

超时与用户取消必须区分，便于 Agent 正确解释。

### 6.9 安全边界

- 第二阶段只允许 backtest；
- 拒绝 live 和 simulate；
- 执行策略前必须完成静态校验；
- 第三方策略属于任意 Python 代码，必须得到用户明确授权；
- Worker 使用独立工作目录；
- 不把账户凭据写入事件、日志或结果摘要；
- 不自动上传策略、配置或回测结果；
- 不修改 OSkhQuant；
- 不自动安装来源不明的软件；
- 不允许策略决定 Worker 输出目录；
- 对超时、异常和崩溃保留审计日志。

### 6.10 Windows 环境最低要求

- Windows 10 或 Windows 11；
- 与 OSkhQuant v2.1.4 兼容的 Python；
- 已安装并可使用的 MiniQMT；
- 可导入 xtquant；
- 有效 userdata_mini；
- 已下载或允许下载所需历史数据；
- OSkhQuant 源码只读；
- 单独可写的 Worker 输出目录。

### 6.11 第二阶段测试建议

继续保留 47 项跨平台测试，并新增：

#### 不需要 MiniQMT 的测试

- Worker JSON Lines 编解码；
- 事件顺序和终止事件；
- 非 Windows 环境拒绝；
- 版本适配器选择；
- 超时与取消状态机；
- 非 backtest 模式拒绝；
- 日志脱敏；
- 结果目录差集定位。

#### Windows + MiniQMT 集成测试

- 环境预检成功与失败；
- 最小无交易策略回测；
- 双均线策略回测；
- 进度事件单调递增；
- 回测成功返回唯一结果目录；
- 策略异常转换为 ErrorInfo；
- 超时后 Worker 可退出；
- 用户取消后无失控子进程；
- Result Parser 可读取真实生成结果；
- OSkhQuant Git 工作区保持干净。

## 七、第二阶段验收标准

- 第一阶段 47 项测试继续全部通过；
- Mac 导入 khquant_devkit 时不会导入 xtquant 或 PyQt5；
- 非 Windows 调用 run_backtest 时返回明确的平台错误；
- Windows Worker 能运行最小回测；
- 日志、进度、错误和完成状态均为结构化事件；
- 支持超时和取消；
- 成功时返回唯一 result_dir 和 BacktestSummary；
- 失败时返回 ErrorInfo，不依赖解析中文日志判断；
- 不支持或触发实盘；
- 不修改 OSkhQuant 源码；
- 不泄露账户、路径或其他敏感信息。

## 八、推荐下一步

第二阶段不应立即导入 khFrame。建议按以下顺序开发：

1. 新增 Worker 数据模型；
2. 定义 JSON Lines 协议；
3. 实现不依赖 OSkhQuant 的 Worker Client；
4. 实现 Windows 环境预检；
5. 为 OSkhQuant v2.1.4 创建独立适配器；
6. 最后接入真实 KhQuantFramework；
7. 用第一阶段 Result Parser 形成闭环。

这种顺序能把跨平台协议问题、Windows 环境问题和 OSkhQuant 适配问题分开验证，避免一次集成过多不可控因素。
