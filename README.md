# 行业数据智能实体挖掘与关系建模系统

完整网站源码：支持政府采购公告与附件接入、实体抽取、关系分析、检索、智能问数、质量检查和 XLSX 导出。

## 项目结构

- `frontend/`：Vue 3、TypeScript、Element Plus、Pinia、ECharts 前端及 Mock、单元测试、端到端测试。
- `backend/`：FastAPI、SQLAlchemy 后端，解析与 OCR、模型调用、后台任务、数据库迁移及测试。
- `deploy/`：部署配置示例和辅助脚本。
- `qa/`：接口冒烟、性能检查与验收清单。
- `docs/operations/`：操作说明。
- `docker-compose.yml`：Web、API、worker 的单机部署配置。
- `SPEC.md`：功能规格参考；运行行为以代码与测试为准。

## Docker 部署

需要 Docker Engine 和 Compose 插件。在仓库根目录执行：

```bash
cp deploy/.env.example .env
python3 backend/tools/hash_review_password.py
openssl rand -hex 32
```

将生成的密码哈希、会话密钥写入 `.env`，按需填写模型 API 配置与 OCR 配置，再执行：

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

`deploy/.env.example` 默认 `WEB_PORT=80`，浏览器访问服务器地址；可在 `.env` 修改端口。首次业务处理需要可用的模型服务。详细说明见 [部署指南](deploy/README.md)。

## 前端开发

需要 Node.js 22+：

```bash
cd frontend
npm ci
npm run dev
```

访问 `http://localhost:5173`。开发模式默认启用 Mock；演示登录用户名为 `reviewer`，密码输入任意非空内容即可，真实后端使用自行配置的凭据。

连接后端时，在 `frontend/.env.local` 设置 `VITE_USE_MOCK=false` 和 `VITE_API_BASE_URL=/api/v1`，开发服务器会将 `/api` 代理到 `http://127.0.0.1:8000`。Compose 部署通过 Nginx 同源代理 `/api/v1`。

智能问数入口为 `/ask`，API 为 `/api/v1/ask`。可根据当前批次以自然语言查询项目、金额及主体关系；真实模型调用使用后端环境配置。`qa/scripts/serve_ask_demo.py` 可启动仅含合成数据的问数演示服务，传入 `--with-model` 时会使用私有环境配置调用真实模型。

```bash
npm run lint
npm run typecheck
npm run test
npm run build
```

## 后端开发

需要 Python 3.10+。先创建并激活虚拟环境：

```bash
cd backend
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
cp .env.example .env
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# 另开终端，在相同目录和虚拟环境下启动：
python -m app.worker
```

Windows 下可用 `Copy-Item .env.example .env` 替代 `cp`。旧 Office、归档格式和 OCR 的系统依赖见 `backend/Dockerfile`。测试命令：

```bash
python -m pytest tests
```

## 脱敏范围

此版本包含源码、配置示例、测试夹具与操作文档。真实环境文件、密钥、密码、会话信息、服务器凭据、数据库、上传文件、运行缓存与原始全量数据均不随代码发布。历史维护脚本中的部署路径已改为通用示例；使用时须按自己的环境配置。第三方组件声明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

提交记录保留在个人分支 `qinyunyi`。
