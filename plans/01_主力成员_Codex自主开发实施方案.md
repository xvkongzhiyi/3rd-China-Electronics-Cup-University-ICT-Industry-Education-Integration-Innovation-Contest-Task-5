# 主力成员 Codex 自主开发实施方案

> 适用角色：主力成员，完整负责后端、数据处理、模型抽取、数据库、五场景和标准导出。  
> 工作模式：与辅助成员零日常同步，独立开发完成后统一合并。  
> 唯一可修改业务目录：`backend/**`。  
> 目标：交付一个可独立启动、可用真实数据验证、接口契约稳定的完整后端。

## 1. 交给 Codex 的启动指令

在主力成员自己的分支或 clone 中打开 Codex，将下面内容作为第一条任务指令。若客户端支持 Goals，可把第一段作为 `/goal`；不支持时作为普通长任务执行。

```text
请完整阅读并严格执行 plans/01_主力成员_Codex自主开发实施方案.md，把它作为本线程的持续完成契约。

最终目标：在 backend/ 内完成赛题五后端的真实数据处理全链路，包括安全上传、后台任务、HTML和主要附件解析、OCR门控、Qwen/DeepSeek结构化抽取、结构校验、规范化数据库入库、检索、五个业务场景、官方三表XLSX导出、性能统计、Docker启动和自动化测试。

完成必须由以下证据证明：全部后端测试通过；至少覆盖计划指定的真实开发样本和独立验证样本；API与本文契约一致；上传到导出端到端流程可以实际运行；模型配置和运行日志可核验；不存在静态或硬编码业务结果。

只允许修改 backend/**。不得修改 frontend/**、qa/**、deploy/**、plans/**、research/** 和官方原始资料。不得引入Neo4j、LangChain、Celery、Redis、GraphRAG、微服务或模型微调，除非现有P0功能全部通过且有确切必要性。

请自主检查现有代码，从当前状态继续开发，不得推倒已通过测试的基础。每完成一个阶段立即运行对应测试并修复。除非缺少模型凭据、官方规则发生不可消解冲突、需要破坏性修改用户数据，或所有安全替代路径均失败，否则不要暂停询问。遇到非关键格式失败时应记录、隔离并继续处理批次。

只有全部P0验收项通过时才能宣布完成。若确实阻塞，必须报告：已尝试路径、命令和错误证据、受影响验收项、可继续完成的部分、解除阻塞所需的最小输入。
```

## 2. 事实来源与优先级

开始编码前必须阅读：

1. `research/05_最终需求与验收矩阵.md`
2. `research/06_系统技术方案.md`
3. `research/04_官方数据集质量分析.md`
4. `research/03_FAQ与规则变更分析.md`
5. 本文件

规则冲突时按以下顺序处理：

1. 后发布且明确适用当前阶段的官方规则。
2. FAQ 对具体问题的官方澄清。
3. 原始赛题。
4. `research/05_最终需求与验收矩阵.md`。
5. 本实施方案的工程约定。

不得修改或覆盖根目录六份官方文件。不得执行文档宏、脚本和嵌入程序。

## 3. 当前基础与禁止重做内容

现有后端已经包含：

- FastAPI 应用入口和健康检查。
- SQLAlchemy 规范化模型。
- 批次、项目、采购包、主体、别名、中标、投标、标的、证据等表。
- HTML ZIP 与附件 ZIP 上传和初步安全校验。
- 项目、标的、主体建议、证据接口。
- 五个业务场景的首版查询。
- 批次隔离、ZIP 安全和场景查询测试。

先运行：

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest
```

若当前测试通过，必须增量开发。不得把已有后端替换成模板工程，不得改为 Django、Flask、Node.js 或微服务。

### 3.1 Git 与阶段检查点

主力成员使用独立分支：

```text
backend-complete
```

Codex 开始前先检查当前分支和工作区，不覆盖已有用户修改。仓库存在且分支条件允许时，每个阶段完成后提交一次：

```text
feat(backend): 完成数据库迁移和作业框架
feat(parser): 完成HTML和主要附件解析
feat(extraction): 接入Qwen或DeepSeek抽取与校验
feat(analytics): 完成五场景和批次隔离
feat(export): 完成官方三表XLSX导出
test(backend): 完成真实样本和端到端验证
```

规则：

- 只暂存 `backend/**`。
- 不提交根目录官方 ZIP、PDF、DOCX、XLSX。
- 不提交 `.env`、API Key、上传文件、SQLite 运行数据库、OCR/模型缓存。
- 不执行强制推送，不重写其他成员提交历史。
- 没有 Git 仓库或所有权安全检查失败时继续完成源码和测试，但不得自行修改系统级 Git 安全配置；在交付报告中说明需要成员账户完成提交。
- 不把提交成功当作阶段完成，测试证据仍然是验收依据。

## 4. 技术栈冻结

### 4.1 运行环境

- 开发兼容：Python 3.10+。
- 最终容器：Python 3.11 slim。
- Web：FastAPI。
- ORM：SQLAlchemy 2，同步 Session。
- 迁移：Alembic。
- 数据库：SQLite WAL。
- 服务：API 进程和 worker 进程共享同一数据库与数据卷。
- 模型接口：OpenAI-compatible HTTP API，但模型系列必须为 Qwen 或 DeepSeek。

### 4.2 允许依赖

核心：

```text
fastapi
uvicorn[standard]
sqlalchemy
alembic
pydantic
pydantic-settings
python-multipart
httpx
```

文档：

```text
lxml
beautifulsoup4（仅在lxml不能简化实现时使用）
pymupdf
pypdf
python-docx
openpyxl
python-calamine或xlrd
Pillow
rapidocr-onnxruntime
```

测试：

```text
pytest
pytest-cov
```

禁止依赖：

```text
LangChain
LlamaIndex
Celery
Redis
Neo4j
GraphRAG
任意多智能体框架
```

### 4.3 目录目标

```text
backend/
├── app/
│   ├── api/routes/
│   ├── core/
│   ├── models.py
│   ├── schemas.py
│   ├── worker.py
│   ├── parsers/
│   │   ├── base.py
│   │   ├── archive.py
│   │   ├── html.py
│   │   ├── pdf.py
│   │   ├── docx.py
│   │   ├── spreadsheet.py
│   │   ├── image.py
│   │   └── registry.py
│   ├── extraction/
│   │   ├── contracts.py
│   │   ├── candidate_locator.py
│   │   ├── llm_client.py
│   │   ├── prompts.py
│   │   ├── validator.py
│   │   └── normalizer.py
│   └── services/
│       ├── ingestion.py
│       ├── analytics.py
│       ├── export_xlsx.py
│       └── quality.py
├── alembic/
├── tests/
│   ├── fixtures/
│   ├── unit/
│   ├── integration/
│   └── e2e/
├── Dockerfile
├── pyproject.toml
└── README.md
```

目录可以根据现状调整，但功能边界不得混成一个超大文件。

## 5. 不可变领域规则

### 5.1 批次隔离

- 所有项目、主体、源文档、复核问题和缓存必须归属 `batch_id`。
- 五场景和检索必须显式使用 `batch_id`。
- 评分上传批次默认只查询自身数据。
- 同名企业在不同批次中不得通过数据库 ID 串联。

### 5.2 金额

- 内部可计算金额一律保存为人民币分的 `INTEGER`。
- 同时保存 `amount_raw`、原始单位和金额范围。
- 项目中标金额、采购包金额、投标报价、标的单价、标的总价必须分开。
- 多标的不得重复累加项目中标金额。
- 联合体或多供应商不得重复累加包级成交金额。
- 无法可靠换算时保持空值并创建复核问题。

### 5.3 数量

- `quantity_value` 使用 Decimal 字符串。
- `quantity_unit` 单独保存。
- `quantity_raw` 保留原文。
- 不得假设数量一定是整数。

### 5.4 空值与原文

- 原文没有的字段必须为 `NULL`。
- 不得用 0、未知、无或模型猜测补全。
- 导出必须使用原始名称。
- 规范实体名称只用于查询和关系分析。

### 5.5 成交范围

只有实际中标或成交的标的进入主评测事实：

- 采购需求、预算、采购意向不进入 `award`。
- 废标、流标包不进入成交统计。
- 框架入围但没有实际成交数量和金额的记录不进入实际交易标的。
- 这些记录可以保留，但 `record_type` 必须区分。

## 6. 后台任务设计

使用数据库队列，不引入 Redis/Celery。

### 6.1 状态

```text
created
queued
processing
completed
failed
```

任务完成的定义：

- 文档解析结束。
- 抽取和校验结束。
- 数据事务已提交。
- 查询和导出已可用。
- 质量统计已经生成。

不得在数据仍不可查询时把任务标记为 `completed`。

### 6.2 Worker

实现：

```powershell
python -m app.worker
```

要求：

- SQLite 下只使用一个写 worker。
- 原子领取一条 `queued` 任务。
- 每篇公告使用独立事务或保存点。
- 单公告失败增加 `failed`，继续下一篇。
- worker 崩溃后可识别和恢复超时的 `processing` 任务。
- 每阶段记录开始时间、结束时间、耗时和错误码。
- 正常关闭时完成当前小事务再退出。

## 7. 压缩包与源文件处理

### 7.1 外层 ZIP

必须检查：

- ZIP 魔数。
- 路径穿越。
- 加密条目。
- 条目数量。
- 单条目大小。
- 累计展开大小。
- 压缩比。
- 重复 UUID。
- 附件无对应 HTML。

### 7.2 嵌套附件

- 最大递归深度默认 3。
- 每个公告设置展开文件数和字节上限。
- 依据魔数判断真实格式，不只看扩展名。
- 实际数据存在扩展名为 `.zip`、内容却是 HTML 的文件，必须识别。
- RAR、7z 没有安全解码器时记录 `unsupported_archive`，不得阻塞整个批次。

### 7.3 内容去重

- 计算 SHA-256。
- 相同文件复用解析、OCR 和模型结果。
- 缓存键至少包含内容哈希、解析器版本、prompt 版本、模型名。

## 8. 文档解析器

所有解析器统一输出：

```json
{
  "document_id": 1,
  "fragments": [
    {
      "page_no": 1,
      "dom_path": null,
      "table_no": 2,
      "row_no": 3,
      "text": "...",
      "bbox": null,
      "metadata": {}
    }
  ],
  "warnings": [],
  "metrics": {"duration_ms": 10}
}
```

### 8.1 HTML

- 使用 lxml。
- 保留标题、公告概要、结果表、主要标的信息、评审表和包信息。
- 删除导航、页脚、脚本和样式噪声。
- 表格按行列输出，保留 DOM 路径和表序号。
- 优先识别真实数据中高频表头同义词。

### 8.2 PDF

- 先验证 `%PDF-` 魔数。
- 优先 PyMuPDF 文本和表格块。
- pypdf 作为降级路径。
- 前三页平均有效文本少于 20 字或关键页无文本时触发 OCR。
- 加密、损坏和伪装 PDF 记录明确错误码。

### 8.3 DOCX

- 读取段落、表格、页眉和页脚。
- 展开合并单元格时保留来源坐标。
- 不执行宏和嵌入对象。

### 8.4 XLSX/XLS

- 使用 data_only 模式读取值。
- 保留工作表名、单元格坐标、合并区域和原始显示值。
- 不执行公式或宏。
- 旧 XLS 无法读取时记录失败并继续。

### 8.5 OCR

- 默认 RapidOCR 本地执行。
- 只处理低文本 PDF 页和图片，不对所有 PDF 盲目 OCR。
- 保留页码、坐标和置信度。
- OCR 低置信度表格行进入复核队列。

## 9. 候选定位与模型抽取

### 9.1 候选定位

规则只负责缩小证据范围：

- 项目名称。
- 采购单位。
- 结果公告标题。
- 中标供应商表。
- 主要标的表。
- 投标人或评审表。
- 包/标段标题。

不得直接把整份几十页附件发送给模型。

### 9.2 模型配置

环境变量：

```text
MODEL_FAMILY=qwen_or_deepseek
MODEL_NAME=
MODEL_VERSION=
MODEL_PARAMETER_SCALE=
MODEL_BASE_URL=
MODEL_API_KEY=
MODEL_TIMEOUT_SECONDS=90
MODEL_MAX_CONCURRENCY=2
MODEL_PROMPT_VERSION=v1
```

启动时要求：

- 模型名能判断属于 Qwen 或 DeepSeek。
- 版本和参数规模非空。
- 未配置时服务可以启动，但 `/health/ready` 返回 `degraded`，抽取任务不得伪装完成。

### 9.3 模型输出

使用 Pydantic 定义固定 Schema，至少包含：

- 项目和公告类型。
- 采购单位。
- 采购包。
- 中标供应商和金额。
- 全部可识别投标主体、审查状态、报价、得分和结果。
- 标的七字段。
- 原文证据引用。
- 模型置信度。

规则：

- temperature=0。
- 最多重试两次。
- 第一次失败只把验证错误反馈给模型修复 JSON。
- 第二次失败进入 `review_issue`，不得把非法 JSON 入库。
- 模型不得推断原文没有的数据。

## 10. 校验和规范化

必须实现：

- 包 ID 与项目 ID 一致性。
- 中标主体存在于对应包竞标事件中；若公告只提供中标主体，则补一条明确标记的 winner participation。
- 单价、数量、总价一致性只做告警，不覆盖原文。
- 只有单位一致且证据充分时计算缺失总价。
- 包和标的无法可靠对应时保存 `mapping_status=unknown`，不强配。
- 企业仅在原始全称完全相同或统一信用代码一致时自动合并。
- 分公司、联合体成员和不同法人不自动合并。

## 11. API 冻结契约

基础前缀：`/api/v1`。

### 11.1 上传与作业

```text
POST /batches
multipart:
  name: string
  batch_type: baseline|evaluation|user
  html_zip: file
  attachment_zip: optional file

202:
{
  "batch_id": 1,
  "job_id": 1,
  "status": "queued",
  "html_count": 100,
  "attachment_count": 92,
  "missing_attachment_count": 8
}
```

```text
GET /batches
POST /batches/{batch_id}/activate
GET /jobs/{job_id}
GET /batches/{batch_id}/quality
```

`GET /jobs/{id}` 返回：

```json
{
  "id": 1,
  "batch_id": 1,
  "status": "processing",
  "total": 100,
  "processed": 30,
  "failed": 2,
  "current_stage": "extracting",
  "started_at": "2026-10-15T00:00:00Z",
  "finished_at": null,
  "error": null
}
```

### 11.2 分页

列表统一：

```json
{
  "batch_id": 1,
  "page": 1,
  "size": 20,
  "total": 100,
  "items": []
}
```

必须提供：

```text
GET /items
GET /items/{item_id}
GET /projects
GET /organizations/suggest
GET /evidence/{fragment_id}
```

### 11.3 五场景

```text
GET  /analytics/purchasers/{org_id}/top-suppliers
GET  /analytics/purchasers/{org_id}/frequent-bidders
GET  /analytics/suppliers/{org_id}/co-bidders
POST /analytics/common-purchasers
POST /analytics/joint-bids
```

响应统一包含：

```json
{
  "batch_id": 1,
  "metric_definition": "明确统计口径",
  "query_ms": 12.3,
  "data": {}
}
```

不得让前端自行重新统计金额、频次和主体交集。

### 11.4 错误

所有业务错误统一：

```json
{
  "error": {
    "code": "INVALID_ARCHIVE",
    "message": "用户可理解的信息",
    "details": {},
    "request_id": "..."
  }
}
```

不得在错误中暴露服务器绝对路径、API Key、模型完整请求或堆栈。

## 12. 五场景精确口径

### S1

- 输入：采购单位。
- 中标供应商和产品供应商分榜。
- 次数：`COUNT(DISTINCT package_id)`。
- 金额：对应实际成交金额。
- 默认金额降序，次数作为第二排序条件，返回 TOP5。

### S2

- 输入：采购单位。
- 投标主体频次按包去重。
- 协同组合默认为无序二元组合。
- 同一包中的同一主体只计一次。

### S3

- 输入：一个供应商。
- 找该主体参与的包和同包其他主体。
- 返回 TOP5 和全部主体。
- 金额是共同出现采购包的实际中标金额，字段名必须表明是关联金额。

### S4

- 输入：两个或更多中标供应商。
- 对各供应商的实际合作采购单位集合取交集。
- 返回每个供应商分别的次数和金额，再提供明确标注的汇总。

### S5

- 输入：两个或更多供应商。
- 只有同一包包含全部输入主体时才返回。
- 返回每个主体的竞标结果。
- 项目数量按采购包去重。
- 总金额对采购包实际中标金额去重求和。

## 13. 官方 XLSX 导出

接口：

```text
GET /api/v1/batches/{batch_id}/export.xlsx
```

必须以 `输出标准样例表.xlsx` 为格式基线，输出三个工作表：

```text
总表
标的表
投标人表
```

最低字段：

- 总表：UUID、标段/合同包、项目名称、采购单位、中标供应商、中标金额。
- 标的表：UUID、标段/合同包、产品服务名称、品目、品牌、规格型号、单价、数量、总价。
- 投标人表：UUID、标段/合同包、名称、类别、通过审查、报价。

规则：

- 项目金额和投标报价以万元输出，保留两位小数。
- 标的单价和总价换算为万元，保留有效小数。
- 空值输出空单元格。
- 数量保留特殊单位和原始表示。
- 名称严格保留原文。
- 包内多主体、多标的不得丢行。

编写格式快照测试，校验工作表名、表头顺序、必填字段、值类型和金额换算。

## 14. 开发阶段与验收门

### 阶段 B1：迁移与作业框架

完成条件：

- Alembic 初始迁移可在空数据库执行。
- worker 能领取和完成测试任务。
- API 和 worker 可同时连接 SQLite WAL。
- 原有测试保持通过。

### 阶段 B2：HTML 端到端

完成条件：

- 至少 5 个真实 HTML 样本完成上传、解析、抽取、入库、检索和导出。
- 多包和服务类样本不会产生虚构标的。
- 证据可回链。

### 阶段 B3：主要附件

完成条件：

- PDF、DOCX、XLSX 各至少 2 个真实样本。
- 扫描 PDF 至少 1 个样本触发 OCR。
- 损坏文件不导致整个批次失败。

### 阶段 B4：合规模型

完成条件：

- Qwen/DeepSeek 实际调用成功。
- 日志包含模型声明、耗时、缓存命中和 prompt 版本。
- 非法 JSON 不入库。
- 缺失字段不被幻觉填充。

### 阶段 B5：关系与导出

完成条件：

- 五场景全部通过独立可复算测试。
- 三表 XLSX 格式测试通过。
- 第二批次同名主体和超大金额不能污染第一批次。

### 阶段 B6：真实样本验证

完成条件：

- 运行 `research/04_官方数据集质量分析.md` 中 25 个开发样本。
- 冻结规则后运行 5 个独立验证样本。
- 输出批次质量报告：成功、部分成功、失败、OCR、模型调用、耗时和缺失字段。

### 阶段 B7：发布

完成条件：

- `docker build` 成功。
- API 和 worker 可用环境变量启动。
- 全部测试通过。
- `/health/live` 为 ok。
- 模型配置齐全时 `/health/ready` 为 ready。
- 从空数据库完成一次小批次端到端测试。

## 15. 测试要求

至少包含：

```text
test_archive_security.py
test_archive_pairing.py
test_html_parser.py
test_pdf_parser.py
test_docx_parser.py
test_spreadsheet_parser.py
test_llm_schema.py
test_validation.py
test_batch_isolation.py
test_analytics_s1.py ... test_analytics_s5.py
test_export_xlsx.py
test_end_to_end.py
```

每次阶段完成运行：

```powershell
python -m compileall -q app tests
python -m pytest
```

不能用全部 mock 证明端到端完成；至少一个端到端测试要读取真实的小型 ZIP fixture。

## 16. 性能目标

- 五场景查询服务端 P95 建议小于 300ms，为前端完整渲染小于 1 秒留余量。
- 禁止场景查询 N+1。
- HTML/附件按流读取。
- OCR 和 LLM 结果按哈希缓存。
- 默认模型并发从 2 开始，根据错误率和额度调整。
- worker 写事务短小，API 读查询有索引。
- 性能结果必须来自真实计时，不得硬编码 `query_ms`。

## 17. 自主决策规则

Codex 可以自行决定：

- 模块内部函数和类名称。
- 不改变 API 的重构。
- 测试 fixture 组织方式。
- 在允许依赖范围内选择较简单的解析方案。
- 非关键错误的隔离和降级路径。

Codex 不得自行决定：

- 改用其他模型系列。
- 改用 Neo4j 或 PostgreSQL 作为必需服务。
- 修改冻结 API 路径和核心响应字段。
- 把缺失字段补为 0。
- 把框架入围当作实际成交。
- 取消 `batch_id` 隔离。
- 修改官方资料。
- 修改前端、QA 或部署编排目录。

## 18. 阻塞和降级策略

| 情况 | 自主处理 |
|---|---|
| 模型 API 暂时失败 | 有限重试、退避、任务保持可恢复，记录错误 |
| 没有模型凭据 | 完成除真实模型调用外全部模块；ready=degraded；列为唯一外部阻塞 |
| RAR/7z 无解码器 | 标记 unsupported，继续其他文件 |
| DOC/WPS 无法解析 | 记录错误和文件信息，不阻塞公告 HTML 结果 |
| PDF 损坏 | 魔数和解析器双重判断，记录失败 |
| 包映射不确定 | mapping_status=unknown，不强配 |
| 金额冲突 | 原文优先，创建 review_issue，不静默覆盖 |
| 单公告失败 | 回滚该公告事务，继续批次 |

## 19. 最终交付清单

主力分支完成时必须存在：

- 完整 `backend/` 源码。
- Alembic 迁移。
- API 和 worker 启动命令。
- 后端 Dockerfile。
- `.env.example`。
- 模型配置说明。
- 全部自动化测试。
- 小型端到端 fixture。
- OpenAPI JSON 或 YAML 导出。
- XLSX 导出样例。
- 25 开发样本和 5 验证样本的机器可读运行摘要。
- 未解决问题清单。

最终状态报告必须列出：

1. 实际完成的 P0 项。
2. 测试命令和结果。
3. 真实样本数量和结果。
4. 模型名称、版本和参数规模。
5. 平均/P95 处理与查询时间。
6. 降级或不支持格式。
7. 合并后辅助成员需要执行的最小步骤。

## 20. 完成判定

只有同时满足以下条件才允许 Codex 宣布完成：

- 后端从上传到 XLSX 导出真实贯通。
- HTML、PDF、DOCX、XLSX 和至少一种 OCR 输入有真实样本证据。
- Qwen/DeepSeek 已实际参与核心抽取。
- 五场景使用数据库真实计算。
- 批次隔离测试通过。
- 官方三表格式测试通过。
- 全部自动化测试通过。
- Docker 构建与健康检查通过。
- 不存在会阻断最终联调的未说明接口变化。

若任一项未满足，状态必须写为“部分完成”或“阻塞”，不得用页面可打开、单元测试部分通过或生成演示数据代替完整完成。
