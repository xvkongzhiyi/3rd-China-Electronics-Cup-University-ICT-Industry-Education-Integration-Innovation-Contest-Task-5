# ICT · 行业数据智能实体挖掘与关系建模

中国电子杯第三届高校 ICT 产教融合创新大赛赛题五项目，主要实现 `plans/01` 的后端工作，并附带可直接使用的 Vue 3 数据核验页面。

系统接收公告 HTML 和附件 ZIP，解析文档及扫描件，调用大模型提取带来源证据的采购实体，建立包级关系模型，提供五类业务查询，并导出官方格式的三张结果表。

**当前可用：**完整上传、队列处理、OCR、模型抽取、检索、证据查看、五场景查询与 XLSX 下载流程。**当前限制：**已有全量成绩来自 `gpt-5.6-luna / xhigh`；DeepSeek 网关实际推理仍返回 503，尚无 DeepSeek 全量成绩；Docker 尚未在具备容器权限的环境验收。本文中的自测结果均不是官方授分。

## 功能

- 按公告 UUID 配对 HTML 与附件，批次之间严格隔离。
- 支持 HTML、PDF、DOC/DOCX、XLS/XLSX、图片，以及递归 ZIP/RAR/7z；按文件内容识别类型。
- 本地 RapidOCR 处理扫描 PDF、图片和 Word 内嵌扫描图，保留页码、原表行、DOM、坐标或证据图。
- 提取产品服务名称、品目、品牌、规格型号、数量、单价、总价，并关联采购单位、供应商和投标人。
- 校验模型 JSON、证据编号和原文事实；缺失字段留空，需求、框架入围、折扣和实际成交分类保存。
- 包级关系查询：合作供应商、高频投标与组合、共同竞标主体、共同采购单位、共同参与项目。
- 导出 `总表`、`标的表`、`投标人表`，金额按万元口径输出；标的价格保留原文有效小数。
- 队列心跳、逐公告检查点、失败重试、解析缓存及模型结果缓存。

```mermaid
flowchart LR
  A[HTML 与附件 ZIP] --> B[文档解析 / OCR]
  B --> C[候选证据与模型抽取]
  C --> D[来源校验与结构化入库]
  D --> E[五场景关系查询]
  D --> F[官方三表 XLSX]
  D --> G[Vue 核验页面]
  E --> G
```

## 快速启动

完整附件解析推荐 Linux。项目要求 Python 3.10+；已有服务器验收使用 Python 3.13，Dockerfile 使用 Python 3.11。Vue 页面已经随 Python 包提供，无需另外安装 Node 或构建前端。

### 1. 安装

```bash
git clone https://github.com/xvkongzhiyi/ICT-.git
cd ICT-

# Debian / Ubuntu：旧 Word、RAR/7z 及 OCR 相关系统库
sudo apt-get update
sudo apt-get install -y antiword catdoc libarchive13 libgl1 libglib2.0-0

cd backend
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
cp .env.example .env
```

### 2. 配置模型

编辑 `backend/.env`，填写模型实际名称、版本、参数规模、接口地址与密钥。OpenAI 兼容接口示例：

```dotenv
MODEL_PROVIDER=openai_compatible
MODEL_FAMILY=qwen_or_deepseek
MODEL_NAME=你的实际模型名
MODEL_VERSION=你的实际版本
MODEL_PARAMETER_SCALE=实际参数规模或明确的未核验说明
MODEL_BASE_URL=https://your-gateway.example/v1
MODEL_API_KEY=在本地填写
MODEL_RESPONSE_FORMAT=json_object
MODEL_THINKING_ENABLED=false
MODEL_COMPLIANCE_VERIFIED=false
```

`MODEL_BASE_URL` 后会追加 `/chat/completions`，不要填写完整推理路径。密钥只放在未提交的 `.env` 或 `.private/` 中。若模型支持当前项目传递的思考参数，可启用 `MODEL_THINKING_ENABLED=true` 并设置 `MODEL_REASONING_EFFORT`。

模型切换、Codex CLI 模式和 DeepSeek 当前状态见 [模型配置](docs/MODELS.md)。未配置模型时可以启动服务查看界面，上传任务的抽取仍需要有效模型；就绪检查会明确提示配置问题。

### 3. 初始化数据库并启动两个进程

终端一，在 `backend/` 中：

```bash
. .venv/bin/activate
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 18081
```

终端二，同样在 `backend/` 中：

```bash
. .venv/bin/activate
python -m app.worker
```

访问：

| 入口 | 地址 |
|---|---|
| Vue 数据核验页 | http://127.0.0.1:18081/review/ |
| API 文档 | http://127.0.0.1:18081/docs |
| 存活检查 | http://127.0.0.1:18081/api/v1/health/live |
| 就绪检查 | http://127.0.0.1:18081/api/v1/health/ready |

打开核验页的“导入新批次”，上传公告 HTML 外层 ZIP 和可选附件外层 ZIP，等待处理完成，随后可检索标的、查看证据、执行五类查询和下载结果。只有 API、没有 worker 时，任务会停留在队列中。

## 数据准备与复测

原始官方数据、大数据库、缓存、运行日志和认证文件不进入 Git。少量解析测试夹具已包含在 `backend/tests/fixtures/`，运行普通测试无需完整数据集、API Key 或真实模型调用。

需要复跑官方公开数据时，把 HTML 外层 ZIP 放到仓库根目录，文件名包含 `html`；附件外层 ZIP 放到 `datasets/attachments.zip`。目录和 SHA-256 见 [数据说明](docs/DATA.md)。

```bash
cd backend
. .venv/bin/activate

# 自动化测试，不触发付费模型调用
python -m pytest

# 以下通过正在运行的 API 和 worker 调用真实模型
PYTHONPATH=. python tools/run_benchmark.py --split smoke
PYTHONPATH=. python tools/run_benchmark.py --split baseline
```

`baseline` 会上传全部原始公告和附件。接口返回的 `batch_id` 是新批次实际编号，不要将历史批次 10 写死到新环境中。真实模型复测会使用所配置接口或 Codex 登录账号的额度。

## 已保存的自测基线

2026-10-16，模型为 **gpt-5.6-luna / xhigh**。详见 [当前状态与评分口径](docs/STATUS.md)，原始汇总见 [summary.json](reports/baseline-2026-10-16/summary.json)。

| 验证项 | 已记录结果 | 解释范围 |
|---|---:|---|
| 全量公告 | 1,038/1,038，0 公告失败 | 处理完成，不等于字段全部正确 |
| 原文及附件叶文件 | 14,271 个已核对 | 14,221 可解析，50 个无文本、不支持或异常 |
| 开发回归 12 份 | 765 个已标注字段事实匹配，F1 100% | 经过迭代的开发集，不是独立全量准确率 |
| 全量 HTML 正向事实 | 22,405/22,457，99.77% | 不覆盖全部附件独有事实和误提 |
| 冻结 36 份来源核验 | 512/517，99.03% | 限定范围内的 HTML 正向事实 |
| 五场景计算校验 | 6,153/6,153 通过 | 验证当前数据库上的计算，不是官方隐藏答案 |
| 固定 100 份冷启动 | 4.937 秒/篇，100/100 完成 | 团队服务器计时，含附件处理，不含网络上传 |
| 浏览器查询至渲染 | 平均约 78 毫秒 | 当前核验页和测试环境 |
| 自动化测试 | 113 项通过，整理后再次通过 | 历史与发布检查 XML 均已保存 |

[三表提取结果](reports/baseline-2026-10-16/results.xlsx)、[测试 XML](reports/baseline-2026-10-16/tests.xml)、[冷启动报告](reports/baseline-2026-10-16/cold100-report.json)、[DeepSeek 接口测试](reports/deepseek-connectivity-2026-10-16/README.md)均已随仓库保存。完整历史数据库、原始大包及大型逐条比对文件仍保留在原工作环境。

整理后的独立目录再次通过113项测试及数据库迁移、API、Vue页面和worker启动检查，见[发布验证记录](reports/publication-check-2026-10-16/README.md)。GitHub Actions测试状态以仓库实际运行结果为准。

## 目录与文档

```text
backend/
  app/                 FastAPI、解析器、抽取、关系查询与 Vue 页面
  alembic/             数据库迁移，当前到 0003
  tests/               自动化测试及小型夹具
  tools/               运行、复测、审计和历史实验工具
  .env.example         无密钥配置模板
docs/                  部署、数据、模型、当前状态与交接说明
plans/                 原始成员分工方案，01 为本次主要实现范围
research/              前期需求和规则研究；历史计划不代表最新状态
reports/               精简的冻结测试证据和三表结果
.github/workflows/     不调用真实模型的自动化测试
```

- [部署与排错](docs/DEPLOYMENT.md)
- [模型配置和全量对比](docs/MODELS.md)
- [数据准备](docs/DATA.md)
- [当前状态、官方评分与剩余事项](docs/STATUS.md)
- [后端详细说明](backend/README.md) / [交付记录](backend/DELIVERY.md) / [评测历史](backend/EVALUATION.md)
- [工具导航](backend/tools/README.md)
- [01 主力成员方案](plans/01_主力成员_Codex自主开发实施方案.md)
- [02 辅助成员方案](plans/02_辅助成员_Codex自主开发实施方案.md)
- [第三方组件声明](THIRD_PARTY_NOTICES.md)

本仓库未为项目自有代码另行指定开源许可证；第三方代码按各自许可证使用。原始赛题、补充 PDF 和完整数据包请通过赛事授权渠道取得。
