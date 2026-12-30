# 自动生成的实证结果表

由 `study/summarize_results.py` 从 `results/summary.csv` 与 `results/raw/*.json` 生成；
不要手工修改本文件。

## 总体

- 项目数：18（16 个异步相关/混合项目 + 2 个同步对照）
- 扫描文件数（含测试）：6619
- 生产路径发现：4；测试路径发现：18
- 严重度：{'low': 2, 'high': 2}
- 报告规则：{'ASB003': 1, 'ASB004': 2, 'ASB005': 1}
- 直接 / 间接：3 / 1；可自动修复：2
- 无作用域基线的直接目标调用：196
- 解析失败：0

## 逐项目

| 项目 | 组别 | 标签 | 文件数 | 生产发现 | 测试发现 | 高/中/低 | 直接/间接 | 基线直接调用 |
|---|---|---|---:|---:|---:|---|---|---:|
| aiogram/aiogram | async | `v3.34.0` | 1270 | 0 | 1 | 0/0/0 | 0/0 | 8 |
| aio-libs/aiohttp | async | `v3.14.5` | 170 | 1 | 6 | 0/0/1 | 1/0 | 5 |
| agronholm/anyio | async | `4.16.0` | 194 | 1 | 2 | 0/0/1 | 1/0 | 8 |
| MagicStack/asyncpg | async | `v0.32.0` | 53 | 1 | 2 | 1/0/0 | 0/1 | 24 |
| fastapi/fastapi | async | `0.170.3` | 1256 | 0 | 0 | 0/0/0 | 0/0 | 43 |
| graphql-python/graphql-core | async | `v3.3.3` | 374 | 0 | 0 | 0/0/0 | 0/0 | 0 |
| encode/httpx | async | `0.29.0` | 60 | 0 | 0 | 0/0/0 | 0/0 | 0 |
| litestar-org/litestar | async | `v2.25.0` | 1252 | 0 | 2 | 0/0/0 | 0/0 | 12 |
| pydantic/pydantic | async | `v2.14.4` | 590 | 0 | 0 | 0/0/0 | 0/0 | 20 |
| pytest-dev/pytest-asyncio | async | `v1.5.0` | 63 | 0 | 0 | 0/0/0 | 0/0 | 0 |
| pallets/quart | async | `0.23.1` | 72 | 0 | 0 | 0/0/0 | 0/0 | 3 |
| redis/redis-py | async | `v8.2.1` | 356 | 1 | 3 | 1/0/0 | 1/0 | 42 |
| encode/starlette | async | `1.11.2` | 84 | 0 | 1 | 0/0/0 | 0/0 | 1 |
| tortoise/tortoise-orm | async | `1.2.0` | 459 | 0 | 1 | 0/0/0 | 0/0 | 3 |
| python-trio/trio | async | `v0.35.0` | 162 | 0 | 0 | 0/0/0 | 0/0 | 13 |
| encode/uvicorn | async | `0.58.0` | 84 | 0 | 0 | 0/0/0 | 0/0 | 3 |
| pallets/flask | sync-control | `3.1.3` | 83 | 0 | 0 | 0/0/0 | 0/0 | 11 |
| psf/requests | sync-control | `v2.34.2` | 37 | 0 | 0 | 0/0/0 | 0/0 | 0 |

## 初始样本与扩展样本

- 初始 13 个项目：文件 2692，生产发现 3，测试发现 11，基线直接调用 111。
- 扩展 5 个项目：文件 3927，生产发现 1，测试发现 7，基线直接调用 85。
