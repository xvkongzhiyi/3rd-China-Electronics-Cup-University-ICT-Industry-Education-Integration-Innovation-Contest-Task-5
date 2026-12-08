# 部署与最终联调

## 前置条件

- Docker Engine 与 Docker Compose v2。
- 主力成员提供可构建的 `backend/Dockerfile` 和可运行的 `python -m app.worker`。
- 将 `deploy/.env.example` 复制为根目录 `.env`，填写赛事允许的 Qwen/DeepSeek 模型声明和密钥；不要提交 `.env`。

## 启动

```powershell
docker compose config
docker compose build
docker compose up -d
docker compose ps
```

默认从 `http://localhost:8080` 访问。仅 `web` 暴露宿主端口；API 由 Nginx 的 `/api/` 反向代理。SQLite、上传文件和缓存分别位于 `app_data`、`uploads`、`cache` 命名卷。

## 健康检查

```powershell
Invoke-RestMethod http://localhost:8080/api/v1/health/live
Invoke-RestMethod http://localhost:8080/api/v1/health/ready
```

`ready` 为 degraded 或失败时，先检查模型名称、版本、参数规模、base URL、存储和数据库；日志或错误页面不得输出密钥。

## 全流程联调

先为 QA 建立独立 Python 环境并安装 `qa/requirements.txt`，再运行：

```powershell
.\deploy\run-integration.ps1 -HtmlZip .\samples\html.zip -AttachmentZip .\samples\attachments.zip -PurchaserId 101 -SupplierIds 201,202 -Python .\.qa-venv\Scripts\python.exe
```

随后在全新浏览器会话中依次确认：上传与进度、质量概览、项目与标的七字段、证据抽屉、五场景表格/图表、标准 XLSX 下载。下载文件使用 `qa/scripts/compare_xlsx.py` 对照官方样例校验。

## 生产 Mock 约束

Docker 构建固定传入 `VITE_USE_MOCK=false`。前端启动逻辑还要求 `DEV=true` 才能注册 MSW。若显式把 `VITE_USE_MOCK=true` 传给生产构建，构建脚本会拒绝执行。

## 备份和恢复

停写后使用 `docker run --rm` 将 `app_data`、`uploads`、`cache` 卷备份到受控目录。恢复前先校验备份路径和目标卷，避免覆盖错误环境。不要把备份、上传包或导出结果提交到仓库。

## 真实后端最小确认项

1. `GET /jobs/{id}` 是否返回 `current_stage`；缺失时前端按 `null` 展示。
2. `GET /batches/{id}/quality` 字段是否与 `QualityStats` 一致。
3. 导出接口的文件名与 Content-Type。
4. 五场景 `data` 字段保持已冻结结构，金额继续使用 `*_fen`。
5. 后端镜像入口与 worker 模块名；不一致只修改 Compose 命令。
