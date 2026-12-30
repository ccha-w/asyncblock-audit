# 固定语料与复现实验

本目录保存 AsyncBlock 课程报告的实证材料。**语料源码不随作业压缩包重新分发**；
`fetch_corpus.py` 会按照 `corpus.json` 中的固定标签、提交、归档 SHA-256 下载并解压。

## 快照设计

- 快照日期：2026-12-30（Asia/Shanghai）。
- 全部项目取当时 GitHub 最新**稳定正式** release 的 tag 与提交；不使用默认分支 HEAD。
- 初始样本 13 个（11 个异步相关 + 2 个纯同步对照：Flask、Requests）；
  初扫只得到 3 条生产路径发现后，追加 5 个异步/混合项目（Litestar、Pydantic、
  Tortoise ORM、aiogram、redis-py），共 **18 个项目（16 个异步相关/混合 + 2 个对照）**。
  追加原因是初扫发现数量少、担心偶然性；报告明确披露这是扩展样本，而非预注册设计。
- `corpus.json` 中每个项目包含 `repo`、`group`、`tag`、`commit`、
  `archive_url`、`archive_bytes`、`archive_sha256`；发布日期来自 GitHub release 元数据。
- 5 个追加项目因 GitHub API 当时触发匿名速率限制，commit 从 GitHub 归档 PAX 头核实，
  `commit_date` 留空；标签、发布时间与归档 SHA-256 已记录。

## 运行

在仓库根目录、已安装项目依赖的环境中：

```powershell
python study/fetch_corpus.py
python study/scan_corpus.py
python study/summarize_results.py
python study/manual_review_summary.py
```

`study/corpus/` 与 `study/.cache/` 已被 `.gitignore` 忽略。下载是唯一需要网络的一步；
扫描和分析不访问网络。

## 脚本

| 文件 | 作用 |
|---|---|
| `corpus.json` | 固定语料清单（标签、提交、归档哈希） |
| `resolve_corpus.py` | 刷新最新版清单；优先复用清单已有项目，`--refresh` 重新解析全部 |
| `fetch_corpus.py` | 下载、校验 SHA-256、安全解压；Windows 上把归档内相对链接物化为普通文件 |
| `scan_corpus.py` | 用 AsyncBlock 扫描（含测试以分别计数），并运行无作用域基线；写 `results/raw/*.json`、CSV、JSON 汇总 |
| `baseline_scope_agnostic.py` | 对照基线：同别名解析、同目标表，但不限制 async 作用域、不处理 `# noqa` 与辅助链 |
| `summarize_results.py` | 从结果重新生成 Markdown 摘要，并校验汇总一致性 |
| `manual_review.csv` | 人工复核逐条结论（见下） |
| `manual_review_summary.py` | 校验每条生产发现都有复核并汇总精确率 |

## 结果文件

- `results/raw/<project>.json`：单项目完整 AsyncBlock JSON 报告，附加 `project` 元数据和扫描耗时。
- `results/production_findings.csv`：仅生产路径发现；`evidence` 列把证据链压成
  `target@line -> target@line` 文本，完整结构仍在 `raw/*.json`。
- `results/summary.csv`：每项目一行；含生产/测试计数、严重度、直接/间接、可修复、基线和文件数。
- `results/summary.json`：聚合数与按项目/规则/类别的计数。

> 重新运行 `scan_corpus.py` 会覆盖 `results/`。不要手改数字；如果手工复核标签变化，
> 应重跑 `manual_review_summary.py` 并更新报告。

## 人工复核协议

`manual_review.csv` 对**生产路径**的每条发现逐条记录：

- `decision`：`true_positive`（机制与上下文准确）、`false_positive`（机制/调用路径不成立）；
- `scope`：`library`、`example`、`docs`、`test_utility` 等，指出是否在产品运行路径；
- `actionability`：`high`、`medium`、`low` 或 `none`，是维护者行动优先级，不与工具严重度混同；
- `rationale`：阅读源码上下文、调用链和文件用途后的证据说明。

复核由一名作者完成并保留原始位置；不声称多人标注一致性。对每个发现，复核者打开源文件
核对：调用所在函数确实由 `async def` 定义、调用链实际可达、API 的同步/阻塞属性与工具
规则一致。若发现误报，应记入报告并考虑修改规则或添加负例测试。

## 结果解读边界

- 语料是便利样本（知名项目、最新版本），不能代表所有 Python 开源项目。
- 一个版本、一个提交、一个工作区状态；不研究历史演化或统计显著性。
- 无作用域基线不是完整竞品，只用于隔离“作用域/卸载/抑制/辅助链”相对直接全局计数的变化。
- 静态工具未执行项目测试，未验证修复后各项目的完整测试套件；修复正确性以工具测试、
  编译验证与示例为主，真实项目 fix 结果单独列在报告。
- “未命中”不等于“没有阻塞”：实例方法、跨模块包装器、C 扩展、数据库驱动等不在范围内。
