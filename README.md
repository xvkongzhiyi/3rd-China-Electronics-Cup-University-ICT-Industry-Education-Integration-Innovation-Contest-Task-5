# “中国电子杯”第三届高校 ICT 产教融合创新大赛 · 赛题五

🎉 **恭喜电子科技大学参赛团队获得“中国电子杯”第三届高校 ICT 产教融合创新大赛先进计算应用赛道赛题五第一名，并获大赛一等奖！**

一份采购公告里，中标金额可能写在正文，供应商和报价明细却藏在附件里。本系统简称“政采智析”，把同一公告的正文与附件放在一起解析，提取项目、采购单位、供应商、标的和金额。评审人员可以从查询结果打开来源证据，核对原文，也可以把当前批次导出为包含总表、标的表、投标人表的 Excel 工作簿。

## 赛事与作品

| 项目 | 信息 |
| --- | --- |
| 赛题 | 先进计算应用赛道 · 赛题五《面向行业数据的智能实体挖掘与关系建模》 |
| 参赛作品 | 面向行业数据的智能实体挖掘与关系建模系统（政采智析） |
| 团队贡献者 | [@xvkongzhiyi](https://github.com/xvkongzhiyi) · [@QinYunyiii](https://github.com/QinYunyiii) |
| 命题单位 | 中国软件与技术服务股份有限公司 |
| 现场决赛 | 2026 年 12 月 3 日至 4 日，南京邮电大学仙林校区 |
| 作品源码 | [Vue 前端](frontend/) · [FastAPI 后端](backend/) · [后台处理任务](backend/app/worker.py) |

赛题和命题单位见[西安电子科技大学本科生院通知](https://bksy.xidian.edu.cn/info/1003/35712.htm)。决赛时间、地点及分组赛制见[南京邮电大学决赛报道](https://cxcy.njupt.edu.cn/2026/1207/c15469a312980/page.htm)。

## 先体验界面

安装 Git 和 Node.js 22 或更高版本，然后获取源码并启动前端。

```sh
git clone https://github.com/xvkongzhiyi/3rd-China-Electronics-Cup-University-ICT-Industry-Education-Integration-Innovation-Contest-Task-5.git zhengcai-zhixi
cd zhengcai-zhixi/frontend
npm ci
npm run dev
```

打开 <http://localhost:5173>。开发模式默认使用内置演示数据，可以从批次列表进入项目和标的详情，查看证据、体验关系分析和智能问数。如果出现演示登录页，用户名为 `reviewer`，密码可填任意非空内容。

## 运行完整系统

### 用 Docker 启动前端、API 和 worker

在装有 Docker Engine 和 Compose 插件的机器上，从仓库根目录复制配置，并生成登录密码哈希与会话密钥。

```sh
cp deploy/.env.example .env
python3 backend/tools/hash_review_password.py
python3 -c "import secrets; print(secrets.token_hex(32))"
```

在根目录 `.env` 中将两项输出分别填入 `APP_AUTH_PASSWORD_HASH` 和 `APP_SESSION_SECRET`。处理新的采购公告还需要可访问的模型服务，请填写 `MODEL_API_KEY` 并按服务商提供的值核对 `MODEL_BASE_URL`、`MODEL_NAME` 和版本配置。OCR 默认在本地运行。

```sh
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

示例配置使用 80 端口，启动后打开 <http://localhost>，用 `reviewer` 和刚才设置的密码登录。端口可在 `.env` 中通过 `WEB_PORT` 调整。API 存活检查在 `/api/v1/health/live`。就绪检查在 `/api/v1/health/ready`，其中 `database` 和 `model_access_verified` 分别反映数据库连接和当前模型的成功抽取记录。[部署指南](deploy/README.md) · [云 OCR 配置](backend/CLOUD_OCR.md)

### 本地开发与前后端联调

后端使用 Python 3.10+，推荐 3.11。从仓库根目录执行以下命令。Windows PowerShell 下用 `.\.venv\Scripts\Activate.ps1` 激活虚拟环境。

```sh
cd backend
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
cp .env.example .env
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

在第二个终端进入 `backend/`、激活同一虚拟环境，然后运行 `python -m app.worker`。API 接收上传和查询请求，worker 从队列取出批次并处理公告。旧版 Office 文件和本地 OCR 所需系统组件见 [后端 Dockerfile](backend/Dockerfile)。

在 `frontend/.env.local` 中写入以下两行，进入 `frontend/` 后运行 `npm ci` 和 `npm run dev`。开发服务器会把 API 请求转发到本机的 8000 端口。

```dotenv
VITE_USE_MOCK=false
VITE_API_BASE_URL=/api/v1
```

**没有模型密钥也可以体验真实 API 的问数和导出。** 先安装上述后端开发依赖，腾出 8000 端口，在已激活虚拟环境的终端回到仓库根目录，执行 `python qa/scripts/serve_ask_demo.py`。保持前端关闭 Mock，打开 `/ask`，选择示例批次，试问“当前批次有多少个项目？”，再点开项目查看来源。这个入口使用独立的合成数据和规则问数。全量原始数据、运行数据库与服务凭据由部署者自行准备。

## 验证与维护

| 从哪里运行 | 命令 | 检查内容 |
| --- | --- | --- |
| `backend/`，已激活虚拟环境 | `python -m pytest tests` | 解析、抽取校验、接口、分析及导出 |
| `frontend/` | `npm run lint`、`npm test`、`npm run build` | 静态检查、单元测试、类型检查和生产构建 |
| `frontend/` | `npx playwright install chromium`，然后 `npm run e2e` | 批次上传、证据查看、五类关系分析、下载和问数布局 |

要在浏览器中复测真实 API，先启动上面的问数示例服务，再给前端测试进程设置 `E2E_REAL_API=true`，运行 `npm run e2e`。该模式会检查连续追问、来源证据和切换批次后的页面状态。

[功能规格](SPEC.md) · [验收脚本与清单](qa/) · [运维文档](docs/operations/) · [第三方组件声明](THIRD_PARTY_NOTICES.md)
