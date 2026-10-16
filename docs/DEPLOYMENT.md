# 部署与排错

## 独立环境

运行步骤以根目录 [README](../README.md) 为准。API 和 worker 必须使用同一份 `.env`、数据库、上传目录和缓存目录，并从 `backend/` 工作目录启动。

- 默认 SQLite：`backend/data/app.db`，开启 WAL、外键和写锁等待。
- 上传：`backend/data/uploads/<batch_id>/`。
- 缓存：`backend/data/cache/<batch_id>/`。
- API 与 worker 分开运行；停止 worker 时发送 SIGTERM，会等待已领取任务的检查点。
- 更新已有数据库前先备份，再执行 `python -m alembic upgrade head`；不要把旧库直接当成最新迁移版本使用。

配置 `MODEL_MAX_CONCURRENCY` 控制模型并发，`PARSER_WORKERS` 控制文件解析进程，`PARSER_PREFETCH_WORKERS` 控制附件提前解析。基线机器使用 16/8/6 和 `PDF_OCR_WORKERS=4`，不代表每台机器都适合该配置；普通环境先用 `.env.example` 的默认值。

## 页面和接口

自带页面位于 `/review/`，通过同源 `/api/v1` 调用服务。Vue 运行时随仓库提供，不依赖 CDN。

| 路径 | 用途 |
|---|---|
| `POST /api/v1/batches` | multipart 上传 `name`、`batch_type`、`html_zip`、可选 `attachment_zip` |
| `GET /api/v1/jobs/{job_id}` | 状态、处理数、失败数、阶段与计时 |
| `POST /api/v1/jobs/{job_id}/retry` | 只重试失败公告 |
| `GET /api/v1/projects?batch_id=...` | 项目列表 |
| `GET /api/v1/items?batch_id=...` | 标的列表 |
| `GET /api/v1/items/{id}` | 标的详情 |
| `GET /api/v1/evidence/{id}` | 原始证据 |
| `GET /api/v1/batches/{id}/quality` | 数据质量和实际模型记录 |
| `GET /api/v1/batches/{id}/export.xlsx` | 官方格式三表 |

完整接口以 `/docs` 或 [基线 OpenAPI 快照](../reports/baseline-2026-10-16/openapi.json) 为准。查询显式传 `batch_id`，不把预置基线数据和新评分批次混算。

## Docker

以下为部署入口，尚未完成实际镜像验收：

```bash
cd backend
docker build -t ict-plan01-backend .
mkdir -p data
docker run --name ict-api --env-file .env \
  -p 127.0.0.1:18081:8000 -v "$PWD/data:/app/data" \
  ict-plan01-backend
```

API 完成迁移并启动后，另一个终端启动共享同一数据卷的 worker：

```bash
cd backend
docker run --name ict-worker --env-file .env \
  -v "$PWD/data:/app/data" ict-plan01-backend python -m app.worker
```

使用相对 `data/` 路径的配置模板可与上述卷映射配合；不要把旧服务器的绝对数据库路径直接复制进容器。Codex 模式还需要独立提供 CLI 登录状态及可执行程序路径，HTTP 模型模式不需要这些登录文件。代理地址应使用容器实际能访问的出口。

原服务器处于受限容器中，Docker 构建遇到 `unshare: operation not permitted`。因此当前验证的是原生 Python 服务，不宣称 Docker 已跑通。

## 常见问题

| 现象 | 排查 |
|---|---|
| 页面能打开，任务一直 queued | 确认 worker 已启动，且与 API 使用同一工作目录和配置 |
| ready 返回 degraded | 查看缺失模型声明、实际调用记录或合规状态；live 正常仅说明服务存活 |
| HTTP 503 / model_not_found | 检查服务商的密钥分组与实际模型通道；`/models` 中存在模型不代表可推理 |
| 旧 Word 读不出 | 确认 `antiword`、`catdoc` 在 PATH；部分损坏/空白文档确实无文本 |
| RAR/7z 无法解析 | 安装系统 libarchive，确认 Python `libarchive-c` 能加载动态库 |
| 查询金额异常 | 区分项目、合同包、标的和报价口径；不要把同一包金额重复求和 |
| 新环境看不到历史批次 | 仓库不包含运行数据库；需要重新导入，或从原环境单独迁移数据库及原始上传文件 |

默认服务监听回环地址。若部署成供评委访问的网站，需由部署环境提供访问控制、反向代理、HTTPS 和上传大小/超时配置；本仓库没有实现独立账号权限系统。
