# 赛题五 · 主力成员后端

新克隆项目请先读[根目录 README](../README.md)。跨环境启动、模型配置、数据准备和当前限制分别见 [docs/](https://github.com/xvkongzhiyi/3rd-China-Electronics-Cup-University-ICT-Industry-Education-Integration-Innovation-Contest-Task-5/blob/a2c6c3c86649ce55174953a6b283affbe2a1f982/docs/STATUS.md)；本文保留原服务器的实现细节和维护约定，`.runtime`、绝对路径及 `artifacts/` 指原工作环境，未随 Git 上传。当时的精简证据位于 [reports/](https://github.com/xvkongzhiyi/3rd-China-Electronics-Cup-University-ICT-Industry-Education-Integration-Innovation-Contest-Task-5/blob/a2c6c3c86649ce55174953a6b283affbe2a1f982/reports/baseline-2026-10-16/README.md)。

最新接口状态：2026-10-16 已用新地址实际请求 DeepSeek，模型列表正常但两种推理请求均返回503“无可用渠道”，未启动 DeepSeek 全量任务。当前全量结果仍来自 Luna，不宣称切换验收完成。

在原有 FastAPI/SQLAlchemy 后端上增量实现。业务修改集中在 `backend/`，前端、方案和官方原件保持原样。

全量交付范围、异常文件、实测速度和评分限制见 `DELIVERY.md`、`EVALUATION.md` 及 `artifacts/final-delivery/index.html`。小样本回归、原文一致性和官方隐藏评测分开记录。

## 运行环境

- deployment-host 项目：`/opt/ict`，后端：`/opt/ict/backend`。
- 已安装的隔离解释器：`.runtime/bin/python`（Python 3.13）；源码要求 Python 3.10+，Dockerfile 使用 Python 3.11。
- API：服务器 `127.0.0.1:18081`；当前 SSH 通道对应本机 `http://127.0.0.1:18081/docs`。
- 数据、上传、缓存和日志位于 `backend/data/`，不进入 Git。完整附件原件位于项目的 `datasets/attachments.zip`。

新环境启动：

```bash
cd backend
python3 -m venv .runtime
.runtime/bin/pip install -e '.[dev]'
cp .env.example .env
# 填写模型配置，然后初始化数据库。
.runtime/bin/alembic upgrade head
.runtime/bin/uvicorn app.main:app --host 127.0.0.1 --port 18081
# 另一个终端，同一工作目录：
.runtime/bin/python -m app.worker
```

deployment-host 已有项目可用 `.runtime/bin/python tools/start_services.py` 启动；更新源码后用 `tools/restart_services.py`。脚本校验项目 PID 归属，保留上传与已提交的公告检查点。

## 模型与 Codex 额度

根据用户最新选择，当前运行模型是 **`gpt-5.6-luna`**，思考强度 `xhigh`，通过现有 Codex CLI 的 ChatGPT 登录调用；不需要另付 OpenAI API Key。模型版本记录为可变别名，闭源参数规模未公开，不虚报具体参数量。先前25+5篇medium基线和各轮100篇xhigh冷启动报告均保留，以最终交付记录中的模型、源码版本和输入清单为准。

```dotenv
MODEL_PROVIDER=codex_cli
MODEL_FAMILY=openai_codex
MODEL_NAME=gpt-5.6-luna
MODEL_VERSION=gpt-5.6-luna-alias
MODEL_PARAMETER_SCALE=closed-weight-not-disclosed
MODEL_BASE_URL=codex://cli
CODEX_BINARY=/opt/conda/bin/codex
MODEL_REASONING_EFFORT=xhigh
MODEL_TIMEOUT_SECONDS=600
MODEL_MAX_CONCURRENCY=16
MODEL_EVALUATION_PROXY_FOR=deepseek-v4-flash
MODEL_PROMPT_VERSION=v8
VISION_ENABLED=true
MAX_PDF_PAGES=1000
MAX_OCR_PAGES=1000
PARSER_WORKERS=8
PARSER_PREFETCH_WORKERS=6
PDF_OCR_WORKERS=4
```

`gpt-6-sol` 和 `gpt-6-luna` 已实际尝试，服务器当前登录均返回模型不支持；`gpt-5.6-luna` 已成功抽取真实公告。模型名不是本地权重，服务通过 Codex 远程推理。每次新抽取会使用该账号额度；没有待处理任务时不调用模型。

**正式参赛差异：**原题评分细则要求 Qwen/DeepSeek，当前按用户要求使用的 GPT 不满足此项。`/api/v1/health/ready` 和质量报告明确返回 `competition_model_compliant=false`。正式切换时设置 `MODEL_PROVIDER=openai_compatible`、真实 Qwen/DeepSeek 的模型名/版本/规模、`MODEL_BASE_URL` 和凭据；核心解析和 API 无需修改。模型来源与赛事资源要求核验后才设置 `MODEL_COMPLIANCE_VERIFIED=true`，不能仅凭网关别名宣称合规。未配置模型或缺少当前模型、强度、提供方的成功调用记录时 ready 为 degraded。

服务器调用依赖用户提供的 7890 代理转发。当前本机后台 `tools/tunnel.py` 同时维持该反向代理和 API 正向通道，密码仅从 `ICT_SSH_PASSWORD` 进程环境读取。也可自行建立 SSH 通道；不要与已占用的同一转发端口冲突。

## 实现与口径

- 两个外层 ZIP 按 UUID 匹配；上传在数据库事务之外进行，检验后再创建批次。
- 有界递归 ZIP/RAR/7z、路径/盘符/符号链接/加密/大小/压缩比检查；魔数识别伪装 HTML/PDF/Office、下载错误页、Word XML 与 gzip。
- lxml HTML、PyMuPDF PDF、python-docx、antiword/catdoc 旧 DOC、openpyxl/xlrd；低文本 PDF、图片及 Word 内嵌扫描图使用本地 RapidOCR。旧 DOC 支持临时补齐 OLE 扇区及快速保存格式回退；内嵌图缺少可信页码时明确留空。保留页码、DOM、原表行、OCR 坐标及证据图。
- 对文件名指向分项报价、成交标的等的扫描 PDF，可设置 `VISION_ENABLED=true`，把最多 `MODEL_MAX_IMAGES=6` 张原页一同交给支持图像的模型；这些字段直接引用图像证据，并可通过 `/evidence/{id}/image` 查看原页。视觉字段不冒充已经逐字通过 OCR 匹配，应结合原图人工复核。
- SHA-256 + 解析器版本 + OCR 配置缓存，进程间锁和原子写入避免重复 OCR；解析进程提前处理大附件，与模型推理重叠。模型缓存包含模型、版本、思考强度、prompt 和输入，按批次隔离；缓存原始响应，重新核验当前来源。
- 模型输出通过严格 JSON Schema 和 Pydantic 校验；证据编号必须有效，名称必须得到对应证据支持，未获证据支持的属性和金额隔离并生成复核问题。
- 包级资金统计与兼容API使用人民币分的整数；标的另存原始价格及金额量纲，API追加精确元字符串，三表按万元保留全部有效小数，避免先按分截断。数量保留原文及Decimal字符串。缺失为NULL。项目总额不复制到每包；共同包金额在S3/S4/S5汇总时去重。
- 需求、预算、废标、无实际成交的框架入围不进入实际成交导出。包映射不确定时保留 unknown。
- 数据库队列原子领取、心跳租约、逐公告检查点、单公告失败隔离；模型并发可配置，模型线程接收纯数据快照，持久化在一个 worker 的主线程完成。
- 64页以上长扫描文件支持4路逐页OCR，结果按原页序归并；通过嵌套进程测试和原始扫描页逐片段一致性核对。通用配置默认1路，deployment-host使用4路。
- 原生报价表去除斜向水印字符；按明确包号（数字、字母、中文）和逐行来源补全字段；折扣和“元/月/条”等单价记录不进入合同总金额汇总。
- 三表表头与官方样例一致，金额单位万元，项目/报价两位小数，标的金额保留有效小数；字符串按文字写入，防止被 Excel 解释成公式。

## 接口与联调

前缀 `/api/v1`。原有冻结路径保留，完整接口见运行服务的 `/openapi.json` 或导出的 `artifacts/openapi.json`。

1. `POST /batches`：multipart 的 name、batch_type、html_zip、可选 attachment_zip，返回 202 与 batch_id/job_id。
2. `GET /jobs/{id}`：真实状态、processed/failed、current_stage、开始/结束时间。
3. `GET /projects`、`GET /items`：显式传 batch_id；分页 size 最大 200。
4. `GET /items/{id}`、`GET /evidence/{id}`：字段和原文来源。
5. 五个 `/analytics/...` 接口按方案冻结契约调用；金额单位为分，由后端统一计算。
6. `GET /batches/{id}/quality`、`GET /batches/{id}/export.xlsx`。
7. 追加的 `POST /jobs/{id}/retry` 只重试失败公告，成功检查点保留。
8. `GET /jobs/{id}` 追加 `import_completed_at`。新任务从两个输入包落盘后、压缩包检查前开始计时，包含排队；旧任务该字段为空，不补造历史时间。更新时先执行 `.runtime/bin/alembic upgrade head`。

辅助成员只需将前端 API 指向该服务或配置 `/api` 反向代理，关闭 Mock，保留每次请求的 batch_id。`GET /batches` 沿用原来的数组响应。当前端与 API 使用同源代理时不需要 CORS。当前服务仅监听回环地址，经 SSH 访问；公网域名、HTTPS、账号由部署方配置。后端附带 `/review/` Vue 3 核验页面，可上传、查看完整批次进度、检索标的/证据、执行五类查询、导出三表和真实浏览器渲染计时；原方案02前端文件未改动。

## 验证与产物

```bash
.runtime/bin/python -m compileall -q app tests
.runtime/bin/python -m pytest
.runtime/bin/python tools/run_benchmark.py --split smoke
.runtime/bin/python tools/run_benchmark.py --split dev
# 开发规则冻结后再执行：
.runtime/bin/python tools/run_benchmark.py --split validation
.runtime/bin/python tools/verify_outputs.py --batch-id <真实批次ID>
.runtime/bin/python tools/audit_real_parsers.py
```

`artifacts/` 保存逐公告运行 JSON、真实导出 XLSX、接口性能结果与 OpenAPI。测试包含真实官方 HTML ZIP 和图片 ZIP，不依赖全套 Mock；模型端到端验证由真实 HTTP benchmark 完成。

运行成功率、字段非空率不等于准确率。没有完整人工金标准时，不虚构准确率/精确率/召回率；模型自评置信度也不作为这些指标。具体执行结果和未完成项见 `DELIVERY.md`。

按官方公开规则进行测试、100 篇预演、接入官方答案与前端渲染计时的方法见 `EVALUATION.md`。之前建议的自建标注集属于诊断工具，不是官方评测。Luna xhigh 也不能证明 DeepSeek 的效果；两者共用接口契约，实际模型必须如实记录。

## Docker 与已知边界

```bash
docker build -t ict-plan01-backend .
docker run --env-file .env -p 8000:8000 -v "$PWD/data:/app/data" ict-plan01-backend
# worker 使用相同数据卷和环境，覆盖命令为 python -m app.worker。
```

Codex 模式还需要在容器内完成 ChatGPT 登录，或安全挂载其认证目录；不把认证文件打包进镜像。容器出口代理应按实际网络配置，不能直接照搬主机的 127.0.0.1。

deployment-host 当前运行在受限容器内，实际 Docker build 返回 `unshare: operation not permitted`，因此不能宣称镜像构建/运行通过。已提供 Dockerfile，现有原生 Python 服务不受此限制。

RAR/7z 需要系统 libarchive，旧 DOC 需要 antiword 和 catdoc，扫描图重组依赖 olefile（已列入pip依赖）。deployment-host 使用项目内antiword/libarchive和系统catdoc，Dockerfile已声明依赖。DWG/GSP、损坏压缩包、源站下载失败内容和空文件仍明确记录，其他文件继续。PDF 默认最多 1,000 页、每文件 OCR 最多 1,000 页，覆盖现有最长 752 页 PDF；仍有有界候选和最多6张视觉页，不能宣称所有附件字段已由独立标注证明无遗漏。正式提交前需完成真实 Qwen/DeepSeek 模型验收、完整独立金标准和具备容器权限的 Docker 验收。
