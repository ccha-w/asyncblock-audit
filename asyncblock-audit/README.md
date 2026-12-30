# AsyncBlock

**面向 Python 异步代码的阻塞调用静态审计工具**

AsyncBlock 使用 [LibCST](https://libcst.readthedocs.io/) 构建语法树并保留源码格式，
在 `async def` 的执行上下文中识别同步休眠、同步 HTTP、同步进程等待和同步文件打开调用。
它还会在同一文件内追踪同步辅助函数的调用链，输出可直接审阅的证据路径，并为适用规则
生成最小化的 `asyncio.to_thread()` 修复补丁。

## 特点

- **作用域感知**：区分同步/异步函数、嵌套函数、lambda、类体、函数默认参数；
  不会把同步代码或 `asyncio.to_thread()` 的延迟执行体误报为事件循环阻塞。
- **导入别名解析**：支持 `import requests as http`、`from time import sleep as nap`、
  `import urllib.request` 等常见写法。
- **同步辅助链**：`async f -> sync helper -> subprocess.run` 只产生一个 `ASB005`
  发现，证据链中包含被调函数、调用位置与根因阻塞点；处理递归和调用环。
- **可操作的结果**：`table`、JSON 1.0、SARIF 2.1.0、离线单文件 HTML；
  HTML 报告不加载外部资源，可筛选严重度、规则和关键字。
- **保守修复**：基于 LibCST 只改写上下文安全的调用，添加私有 `asyncio` 别名导入，
  并在原始代码可编译时验证修复后代码仍可编译。默认只预览，显式 `--write` 才落盘。
- **可复现实验**：18 个固定标签与提交的开源仓库、原始结果、汇总数据、人工复核模板
  和复现脚本全部随仓库提供。

## 规则

| 编号 | 名称 | 默认严重度 | 可否自动修复 | 目标示例 |
|---|---|---:|---:|---|
| ASB001 | 异步函数中的阻塞休眠 | 中 | 是 | `time.sleep()` |
| ASB002 | 异步函数中的同步 HTTP | 高 | 是 | `requests.get()`、`httpx.post()`、`urllib.request.urlopen()` |
| ASB003 | 异步函数中的同步进程/等待 | 高 | 是 | `subprocess.run()`、`os.system()`、`os.waitpid()` |
| ASB004 | 异步函数中的同步文件打开 | 低 | 否（需重构完整 I/O） | `open()`、`io.open()`、`codecs.open()` |
| ASB005 | 经同文件同步辅助函数的间接阻塞 | 继承根因 | 是（调用点未被 await 时） | `async f -> helper -> time.sleep()` |

`ASB004` 故意不自动修复：把 `open()` 直接写成 `asyncio.to_thread(open, ...)` 仍然会
在事件循环线程中构造文件对象；需要把“打开 + 读取/写入 + 关闭”的完整操作迁移到线程或
异步文件 API。`ASB005` 的严重度继承实际阻塞根因；`# noqa` 可写报告编号或根因编号。

## 快速开始

要求 Python 3.10+。在仓库根目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\asyncblock.exe scan examples
```

Linux/macOS 对应把可执行文件路径换成 `.venv/bin/asyncblock`。

扫描一个或多个文件/目录：

```powershell
asyncblock scan src tests
asyncblock scan . --include-tests
asyncblock scan . --format html --output reports/audit.html
asyncblock scan . --format sarif --output reports/audit.sarif
asyncblock scan . --select ASB001,sync-http --fail-on high
```

默认跳过 `tests/`、`test_*.py`、`*_test.py`、`test.py`、`conftest.py` 以及虚拟环境、
构建目录等；`--include-tests` 会纳入测试文件并在 JSON/HTML 中保留 `is_test` 标志。
所有扫描都是本地离线操作，不读取网络、不上传源码。

`scan` 退出码：`0` 没有达到 `--fail-on` 阈值的发现；`1` 有达到阈值的发现；
`2` 参数或配置错误。解析失败的文件记录在 `parse_errors` 中，不影响其他文件继续扫描。

## 自动修复

```powershell
asyncblock fix examples/demo.py                 # 仅预览 unified diff，不落盘
asyncblock fix examples/demo.py --check         # CI 模式：有改动时退出码为 1
asyncblock fix examples/demo.py --write         # 真正写回文件
```

修复只针对上下文安全的直接调用或同文件同步辅助调用：

- 如果调用已被 `await`、位于类体（不能写 `await`）或 f-string 内，`Finding.fixable` 为
  `false`，只报告不改写；
- 修复变换 `time.sleep(x)` → `(await _asyncblock_asyncio.to_thread(time.sleep, x))`，
  并在模块 docstring/`__future__` 导入之后补入私有别名导入；
- `fix --write` 可能改变线程、异常传播、取消语义和共享对象访问；运行项目自身测试后才合并；
- 当前工具不修复 `ASB004`，也不会把 CPU 密集运算自动迁移到线程池。

## 配置

在项目 `pyproject.toml` 中配置，CLI 会自动从当前目录向上查找最近的 `pyproject.toml`：

```toml
[tool.asyncblock]
select = ["ASB001", "ASB002", "ASB003", "ASB004", "ASB005"]
ignore = []
include_tests = false
exclude = ["docs/**", "vendor/**"]
min_severity = "low"
fail_on = "high"
```

`select`/`ignore` 同时接受规则编号、规则别名和类别（例如 `sync-http`）。
命令行显式给出的 `--select`/`--ignore` 会替换对应配置列表，`--exclude` 追加到配置的
排除列表；`--exclude-tests` 与 `--include-tests` 可互相覆盖。也可用 `--config FILE`
指定配置文件。配置项未知或取值错误时退出码为 2。

查询规则：

```powershell
asyncblock rules
asyncblock rules ASB002 --format json
```

## 结果格式

- `--format table`：终端摘要，适合开发时快速查看。
- `--format json`：稳定的数据契约（见 [docs/OUTPUT_SCHEMA.md](docs/OUTPUT_SCHEMA.md)），
  包含 `summary`、扫描文件列表、解析错误与每条发现的证据链。
- `--format sarif`：SARIF 2.1.0，可上传 GitHub code scanning；包含行/列、规则索引、
  `partialFingerprints` 和辅助链的 `relatedLocations`。
- `--format html`：单个自包含 HTML 文件，内嵌 CSS/JS，支持筛选和打印。

指纹由路径、报告规则、根因规则、函数名、目标 API 和同组序号哈希得到；只移动代码行
不会改变指纹，新增同目标调用可能改变后续序号。示例 JSON 可在
[examples/demo.py](examples/demo.py) 与 `examples/` 中直接运行查看。

## 项目结构

```text
asyncblock-audit/
├─ src/asyncblock/         # 分析器、修复器、CLI、配置和四种报告器
├─ tests/                   # 86 个自动化测试（分析、修复、配置、报告、CLI）
├─ examples/                # 可运行示例与样例 HTML 报告
├─ study/                   # 固定语料、复现脚本、原始结果与汇总数据
├─ docs/                    # 课程报告（MD/DOCX/PDF）、图表、提交材料与模板
├─ .github/                 # CI、issue/PR 模板
├─ pyproject.toml
├─ LICENSE                  # MIT
└─ README.md
```

关键模块：

| 模块 | 责任 |
|---|---|
| `analyzer.py` | LibCST 解析、作用域遍历、别名解析、抑制处理、辅助链与指纹 |
| `rules.py` | 规则目录、目标 API 索引、严重度/类别 |
| `fixer.py` | 定位修复目标、LibCST 重写、导入注入、编译验证与 diff |
| `reporters/` | 终端、JSON、SARIF、HTML 渲染 |
| `config.py` | `[tool.asyncblock]` 的读取与校验 |
| `discovery.py` | 确定性文件发现、测试文件识别、默认忽略 |

## 开发与验证

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest --cov=asyncblock --cov-report=term-missing
.\.venv\Scripts\ruff.exe check src tests study
.\.venv\Scripts\ruff.exe format --check src tests study
.\.venv\Scripts\python.exe -m build --no-isolation
```

当前基线：**86 个测试全部通过，语句/分支综合覆盖率 92.73%，Ruff 检查通过**。
覆盖率的测量命令和原始报告写在 `docs/report/` 中；CI 在 Python 3.10/3.11/3.12 上重复
lint、测试和构建步骤。

## 复现开源项目实证

`study/corpus.json` 固定 18 个仓库的标签、提交、归档下载地址、字节数和 SHA-256。
需要联网获取归档，但扫描本身离线：

```powershell
.\.venv\Scripts\python.exe study\fetch_corpus.py
.\.venv\Scripts\python.exe study\scan_corpus.py
.\.venv\Scripts\python.exe study\summarize_results.py
```

`study/resolve_corpus.py` 仅在刻意刷新研究快照时使用（GitHub API 有速率限制）。
`study/results/raw/*.json` 是每个项目的原始报告，`study/results/summary.csv` 是汇总表；
完整结果、人工复核与局限讨论见 [docs/report/AsyncBlock_课程大作业报告.md](docs/report/AsyncBlock_课程大作业报告.md)。

## 已知局限与设计边界

- 仅追踪**同一文件**中直接定义的同步辅助函数及 `self`/`cls` 方法，不做跨模块调用图、
  动态分发、函数参数回调或别名变量传播。
- 只识别 `rules.py` 中列出的高置信目标；自定义包装器、`httpx.Client.get`、
  `Path.read_text` 等实例方法暂不识别，可能漏报。
- 不推断对象类型，不执行源码；不会判断阻塞时长、线程安全、取消语义和业务可接受性。
- 同一作用域同名重定义、动态修改模块绑定等极端语法结构未建模；不要把它当作安全审计器。
- 自动修复是行为变更，不是等价语义证明；适合作为人工评审的起点。

## 参考文献与许可

实现依赖 [LibCST](https://github.com/Instagram/LibCST)（MIT）及 Python 标准库。
报告参考文献见 `docs/report/`。本项目代码以 [MIT License](LICENSE) 发布；
研究语料版权归各自开源项目所有，仅保留版本元数据与统计结果，不重新分发源码。
