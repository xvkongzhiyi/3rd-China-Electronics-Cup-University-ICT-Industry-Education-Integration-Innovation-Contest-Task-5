# 辅助成员 Codex 自主开发实施方案

> 适用角色：辅助成员，完整负责前端、Mock API、质量验收、端到端测试和部署编排。  
> 工作模式：与主力成员零日常同步，独立开发完成后统一合并。  
> 禁止修改：`backend/**`。  
> 目标：在没有真实后端可用的情况下，依照冻结契约完成可构建、可测试、切换真实 API 后即可联调的完整评审端。

## 1. 交给 Codex 的启动指令

在辅助成员自己的分支或 clone 中打开 Codex，将下面内容作为第一条任务指令。若客户端支持 Goals，可把第一段作为 `/goal`；否则作为普通长任务执行。

```text
请完整阅读并严格执行 plans/02_辅助成员_Codex自主开发实施方案.md，把它作为本线程的持续完成契约。

最终目标：独立完成赛题五的Vue 3评审前端、严格契约化Mock API、前端测试、QA验收工具、Docker/Nginx部署编排和最终联调脚本。所有页面必须覆盖真实上传、任务进度、数据质量、项目和标的检索、证据查看、五个业务场景及标准XLSX下载。开发期间使用Mock，生产构建默认关闭Mock。

完成必须由以下证据证明：npm构建通过；前端单元测试和关键E2E测试通过；所有冻结接口都有类型和Mock；异常、空值、多包、多主体和失败状态均有测试；Docker/Nginx配置可验证；不存在硬编码比赛结果；切换VITE_USE_MOCK=false后不需要重写页面业务逻辑。

允许修改 frontend/**、qa/**、deploy/**、docs/operations/** 和根目录docker-compose.yml。不得修改 backend/**、research/**、plans/** 或官方原始资料。不得自行改变API路径、核心字段、金额单位、任务状态和batch_id规则。

请自主从零建立缺失目录并持续实现、运行测试、检查构建和修复错误。除非冻结契约存在内部矛盾、缺少完成工作必需且无法模拟的输入、需要修改backend/**，或所有安全替代路径均失败，否则不要暂停询问。遇到真实后端尚不可用时继续用Mock、契约测试和静态fixture完成全部可独立工作。

只有全部前端和QA验收项通过时才能宣布完成。若阻塞，必须报告：已完成模块、可复现证据、阻塞的具体契约字段、最小后端适配需求及不修改后端时的替代方案。
```

## 2. 事实来源与优先级

开始前必须阅读：

1. `research/05_最终需求与验收矩阵.md`
2. `research/06_系统技术方案.md`
3. `research/04_官方数据集质量分析.md`
4. 本文件

前端不得根据直觉重新定义业务口径。所有次数、金额、交集和 TOP5 都由后端计算；前端负责输入、展示、筛选、可视化和错误反馈。

## 3. 目录所有权

允许创建或修改：

```text
frontend/**
qa/**
deploy/**
docs/operations/**
docker-compose.yml
```

禁止修改：

```text
backend/**
research/**
plans/**
根目录官方PDF/DOCX/XLSX/ZIP
```

若冻结契约与真实后端不一致，只在最终联调阶段修改：

```text
frontend/src/api/**
frontend/src/types/api/**
```

不得为了适配后端而在页面组件中散落字段转换。

### 3.1 Git 与阶段检查点

辅助成员使用独立分支：

```text
frontend-qa-complete
```

Codex 开始前检查当前分支和未提交修改。仓库存在且分支条件允许时，每个阶段完成后提交一次：

```text
feat(frontend): 建立Vue工程和冻结API适配层
feat(frontend): 完成批次上传和数据检索
feat(analytics-ui): 完成五个业务场景页面
test(qa): 完成Mock、前端测试和独立验收工具
feat(deploy): 完成Nginx和Docker Compose编排
```

规则：

- 只暂存本方案允许修改的目录和 `docker-compose.yml`。
- 不提交官方数据集、输出工作簿、真实上传文件或大体积测试产物。
- 不提交 `.env`、密钥、浏览器录像和调试缓存。
- 不执行强制推送，不重写主力分支历史。
- 没有 Git 仓库或所有权安全检查失败时继续完成代码和测试，但不得自行修改系统级 Git 安全配置；在交付报告中说明需要成员账户完成提交。
- 最终合并前保持 Mock fixture 与生产源码物理分离。

## 4. 技术栈冻结

### 4.1 前端

- Node.js 22。
- Vue 3。
- TypeScript，开启 strict。
- Vite。
- Vue Router。
- Pinia。
- Element Plus。
- ECharts。
- Axios。
- MSW 用于 Mock API。
- Vitest + Vue Test Utils。
- Playwright 用于关键 E2E；若环境无法安装浏览器，保留测试并记录阻塞，至少完成 Vitest 和构建。

禁止：

- Nuxt。
- React。
- 低代码平台。
- 另建 Node 后端代理业务层。
- 前端计算五场景核心统计。
- 将大 ZIP 解压到浏览器内存。

### 4.2 推荐目录

```text
frontend/
├── src/
│   ├── api/
│   │   ├── client.ts
│   │   ├── batches.ts
│   │   ├── resources.ts
│   │   └── analytics.ts
│   ├── types/api/
│   ├── stores/
│   ├── router/
│   ├── layouts/
│   ├── components/
│   │   ├── BatchSelector.vue
│   │   ├── OrganizationSelector.vue
│   │   ├── AmountText.vue
│   │   ├── EvidenceDrawer.vue
│   │   ├── QueryMetric.vue
│   │   └── AsyncState.vue
│   ├── views/
│   │   ├── DashboardView.vue
│   │   ├── BatchView.vue
│   │   ├── ItemListView.vue
│   │   ├── ItemDetailView.vue
│   │   ├── ProjectListView.vue
│   │   └── analytics/
│   ├── mocks/
│   │   ├── browser.ts
│   │   ├── handlers/
│   │   └── fixtures/
│   ├── utils/
│   └── tests/
├── e2e/
├── Dockerfile
├── nginx.conf
├── package.json
└── README.md
```

## 5. 环境与构建约定

环境变量：

```text
VITE_API_BASE_URL=/api/v1
VITE_USE_MOCK=true
VITE_APP_TITLE=行业数据智能实体挖掘平台
VITE_POLL_INTERVAL_MS=1500
```

约束：

- 开发默认可用 Mock。
- 生产构建默认 `VITE_USE_MOCK=false`。
- 若生产构建检测到 Mock 开启，构建应失败或显示明确警告。
- API 地址只从环境变量读取。
- 不提交 `.env.local`。

必须提供脚本：

```json
{
  "scripts": {
    "dev": "vite",
    "build": "vue-tsc -b && vite build",
    "test": "vitest run",
    "test:watch": "vitest",
    "e2e": "playwright test",
    "lint": "eslint ."
  }
}
```

## 6. 冻结 API 契约

基础地址：

```text
/api/v1
```

### 6.1 通用错误

```typescript
export interface ApiErrorEnvelope {
  error: {
    code: string
    message: string
    details: Record<string, unknown>
    request_id: string | null
  }
}
```

Axios 拦截器负责：

- 解析该错误结构。
- 显示用户可理解消息。
- 未识别错误显示通用提示。
- 不直接显示堆栈、HTML 或服务器路径。
- 401、403、404、422、500 分别处理。

### 6.2 批次

```typescript
export type BatchType = 'baseline' | 'evaluation' | 'user'
export type JobStatus = 'created' | 'queued' | 'processing' | 'completed' | 'failed'

export interface Batch {
  id: number
  name: string
  batch_type: BatchType
  status: JobStatus
  is_active: boolean
}

export interface BatchUploadResponse {
  batch_id: number
  job_id: number
  status: JobStatus
  html_count: number
  attachment_count: number
  missing_attachment_count: number
}
```

接口：

```text
POST /batches
GET  /batches
POST /batches/{batch_id}/activate
GET  /batches/{batch_id}/quality
GET  /batches/{batch_id}/export.xlsx
```

上传使用 multipart：

```text
name
batch_type
html_zip
attachment_zip（可选）
```

浏览器只上传文件，不解压、不读取 3.5GB 内容。

### 6.3 作业

```typescript
export interface Job {
  id: number
  batch_id: number
  status: JobStatus
  total: number
  processed: number
  failed: number
  current_stage: string | null
  started_at: string | null
  finished_at: string | null
  error: string | null
}
```

轮询规则：

- queued/processing：每 1.5 秒轮询。
- completed/failed：停止轮询。
- 页面卸载时取消定时器和未完成请求。
- 连续网络错误指数退避，最大 10 秒。
- failed 显示错误摘要，但保留已处理数量。

### 6.4 分页

```typescript
export interface PageResult<T> {
  batch_id: number
  page: number
  size: number
  total: number
  items: T[]
}
```

页码从 1 开始。

### 6.5 标的

```typescript
export interface LineItemSummary {
  id: number
  project_id: number
  project_name: string
  package_id: number
  package_key: string
  product_service_name: string
  category: string | null
  brand: string | null
  model: string | null
  unit_price_fen: number | null
  quantity: string | null
  total_price_fen: number | null
  record_type: string
}
```

接口：

```text
GET /items?batch_id=&q=&category=&brand=&package=&page=&size=
GET /items/{item_id}
```

详情必须容忍所有七字段为 null，但产品服务名称除非后端明确允许不得为空。

### 6.6 项目和主体

```text
GET /projects?batch_id=&q=&purchaser=&supplier=&page=&size=
GET /organizations/suggest?batch_id=&q=&type=&limit=
GET /evidence/{fragment_id}
```

主体选择器：

- 输入少于 1 个字符不请求。
- 300ms 防抖。
- 请求必须带当前 `batch_id`。
- 显示主体类型。
- 保存后端 ID，不用名称作为查询主键。

### 6.7 五场景通用响应

```typescript
export interface AnalyticsResponse<T> {
  batch_id: number
  metric_definition: string
  query_ms: number
  data: T
}
```

接口：

```text
GET  /analytics/purchasers/{org_id}/top-suppliers?batch_id=&limit=5
GET  /analytics/purchasers/{org_id}/frequent-bidders?batch_id=&limit=5&combo_limit=5
GET  /analytics/suppliers/{org_id}/co-bidders?batch_id=&limit=5
POST /analytics/common-purchasers
POST /analytics/joint-bids
```

POST 请求：

```json
{
  "batch_id": 1,
  "supplier_ids": [10, 11],
  "page": 1,
  "size": 20
}
```

多主体场景至少选择两个不同主体，否则前端阻止提交。

## 7. 金额、数量与空值显示

### 7.1 金额

API 的 `*_fen` 都是人民币分。

实现统一函数：

```typescript
formatFen(value: number | null, unit: 'yuan' | 'wan' = 'yuan'): string
```

规则：

- null 显示 `—`。
- 元保留两位小数并使用千分位。
- 万元默认保留两位，可在标的详情显示更多有效小数。
- 0 必须显示为 0，不能和 null 混淆。
- 图表 tooltip 和表格使用同一格式化函数。

### 7.2 数量

- 直接显示后端 `quantity` 或 `quantity_raw`。
- 不用 `parseInt`。
- 支持 `12.75㎡`、`1套`、`1批`。

### 7.3 长文本

- 企业名称、规格型号和产品名称可以换行或省略显示。
- 鼠标悬停或详情中能查看完整原文。
- 不在前端改写原始名称。

## 8. 页面实施要求

### 8.1 全局布局

左侧菜单：

```text
数据概览
批次与上传
项目检索
标的检索
场景一：合作供应商
场景二：高频投标与组合
场景三：共同竞标主体
场景四：共同采购单位
场景五：共同参与项目
```

顶部必须显示当前激活批次。没有批次时，所有依赖数据的页面引导用户先上传或选择批次。

### 8.2 数据概览

展示：

- 公告数。
- 附件数。
- 已解析、失败、需复核数。
- 标的数。
- 采购单位、供应商、投标人数。
- OCR 页数。
- 模型调用数和缓存命中数。
- 缺失字段分布。
- 文件格式分布。

所有数据来自 `/batches/{id}/quality`，前端不扫描数据集。

### 8.3 批次与上传

功能：

- 输入批次名称和类型。
- HTML ZIP 必选。
- 附件 ZIP 可选。
- 显示文件名和大小。
- 禁止非 ZIP 扩展名，但后端仍负责真正安全校验。
- 显示上传、排队、解析、抽取、完成或失败状态。
- 显示 processed/total/failed。
- 可激活批次。
- 完成后提供标准 XLSX 下载。

上传期间不得把文件内容读入前端内存做解析。

### 8.4 项目检索

- 项目名称。
- 采购单位。
- 中标供应商。
- 分页。
- 点击进入项目相关包和标的；若后端未提供项目详情接口，可通过已有检索条件组合展示，不自行新增接口。

### 8.5 标的检索

筛选：

- 名称。
- 品目。
- 品牌。
- 采购包。
- 分页。

列表至少显示七字段、项目、包和记录类型。详情抽屉或详情页显示来源证据。

### 8.6 场景一

- 输入一个采购单位。
- 中标供应商和产品供应商必须分开展示。
- 表格显示名称、次数和金额。
- 横向柱状图默认展示金额 TOP5。
- 显示后端 `metric_definition`。

### 8.7 场景二

- 输入一个采购单位。
- 一个表格显示高频投标主体。
- 一个表格显示高频二元组合。
- 可用柱状图和简洁关系图。
- 组合名称不得拼接后再参与计算，只用于展示。

### 8.8 场景三

- 输入一个供应商。
- 显示 TOP5 和全部共同参与主体。
- 显示共同包数和关联成交金额。
- 关系图节点数量过多时只画 TOP5，完整结果保留在表格。

### 8.9 场景四

- 输入两个或更多中标供应商。
- 显示共同采购单位。
- 每个采购单位展开显示各供应商次数和金额。
- 不把某供应商缺失的采购单位显示成共同采购单位。

### 8.10 场景五

- 输入两个或更多供应商。
- 分页显示项目、采购包、采购单位、每个主体的竞标结果和包成交金额。
- 显示共同参与包数量和总金额。
- 主体结果用标签展示，不通过颜色作为唯一信息。

## 9. 图表规范

- 图表不是结果的唯一载体，必须同时有表格。
- 颜色稳定，同一主体在同一页面尽量保持同色。
- 空数据不渲染空坐标轴，显示解释性空状态。
- 图表 resize 时自适应。
- tooltip 显示完整主体名、次数和金额。
- 禁止复杂 3D 图、粒子动画和影响性能的背景效果。
- 查询完成到图表完整渲染的前端开销目标小于 500ms。

## 10. Mock API

使用 MSW 拦截 `/api/v1/**`。

### 10.1 必须覆盖的正常数据

- 两个批次，其中一个 active。
- 100 条上传批次进度。
- 项目和标的分页。
- 五场景完整响应。
- 证据文本。
- 质量统计。
- XLSX 下载可以返回一个测试 Blob。

### 10.2 必须覆盖的边界数据

- 无附件公告。
- 字段为 null。
- 金额为 0 与金额为 null。
- 多采购包。
- 多中标供应商。
- 联合体。
- 同一包多个投标主体。
- 数量为小数和特殊单位。
- 超长企业名称。
- 场景查询无结果。
- 作业失败。
- 部分公告失败但批次完成。
- 422 非法 ZIP。
- 500 服务错误。
- 请求超时。

Mock 业务结果只放在：

```text
frontend/src/mocks/**
```

任何生产页面组件中不得写死主体名、金额或排名。

## 11. Pinia 状态设计

只建立必要 Store：

### batchStore

- `batches`
- `activeBatchId`
- `activeBatch`
- `loadBatches()`
- `activateBatch()`

当前批次可持久化到 localStorage，但启动后必须与后端批次列表校验，失效时清除。

### jobStore

- 当前上传任务。
- 轮询控制。
- 离开页面取消轮询。

不得把所有检索结果永久放入全局 Store；页面查询使用局部状态，避免跨批次残留。

## 12. QA 目录与验收记录

建立：

```text
qa/
├── README.md
├── sample_manifest.md
├── checklists/
│   ├── upload.md
│   ├── extraction.md
│   ├── analytics.md
│   ├── export.md
│   └── deployment.md
├── expected/
│   ├── development_samples.json
│   └── validation_samples.json
├── scripts/
│   ├── api_smoke.py
│   ├── compare_xlsx.py
│   └── performance_probe.py
└── issues/
    └── issue_template.md
```

辅助成员不修改官方数据，只记录样本 UUID、人工期望和验证结果。

### 12.1 开发样本

使用 `research/04_官方数据集质量分析.md` 中的 25 个开发样本进行检查。

### 12.2 独立验证样本

以下 5 个样本在功能冻结前不得用于针对性调参：

```text
t20260212_26175022
t20260306_26239179
t20260703_26870819
t20260812_27118438
t20260905_27275031
```

### 12.3 人工检查字段

- 项目名称。
- 采购单位。
- 包/标段。
- 中标供应商。
- 中标金额。
- 投标主体及结果。
- 标的七字段。
- 是否真实成交。
- 证据位置。

状态只允许：

```text
correct
incorrect
missing_in_source
missed_by_system
ambiguous
unsupported
```

不得把 `missing_in_source` 计为系统错误，也不得把模型猜测计为正确。

## 13. XLSX 验收工具

虽然 XLSX 由后端生成，但辅助成员负责独立验证。

`qa/scripts/compare_xlsx.py` 检查：

- 工作表严格为总表、标的表、投标人表。
- 表头和顺序符合官方样例。
- 蓝色必填字段存在。
- UUID 和包字段不为空。
- 项目金额和投标报价以万元、两位小数输出。
- 标的金额为万元并保留有效精度。
- 空值不是字符串 `null`、`None`、`未知` 或数字 0。
- 数量保留文本单位。
- 工作簿可以被 openpyxl 重新读取。

脚本不得改写官方 `输出标准样例表.xlsx`。

## 14. 自动化测试

### 14.1 Vitest

至少测试：

- 金额格式化中 null 和 0 的区别。
- 数量文本保留。
- 批次切换后旧查询结果清空。
- 多主体输入去重且至少两个。
- API 错误 envelope 显示。
- 作业完成后停止轮询。
- 页面卸载后取消轮询。
- 场景空结果。
- Mock 关闭逻辑。
- 七字段表格和详情。

### 14.2 Playwright

至少覆盖：

1. 选择批次并打开标的列表。
2. 上传两份 ZIP 并观察任务完成。
3. 执行五个场景查询。
4. 打开证据详情。
5. 下载 XLSX。
6. 后端返回 422 时显示错误。

Mock E2E 和真实 API E2E 使用同一页面操作。真实 API 模式可以在最终合并后执行。

### 14.3 每阶段命令

```powershell
npm run lint
npm run test
npm run build
```

安装 Playwright 浏览器成功时再运行：

```powershell
npm run e2e
```

## 15. 部署编排

### 15.1 前端 Dockerfile

两阶段构建：

1. Node 22 构建静态文件。
2. Nginx 提供静态资源和 API 反向代理。

### 15.2 Nginx

要求：

- `/api/` 代理到 `api:8000`。
- Vue Router history fallback 到 `/index.html`。
- 上传大小至少支持官方 3.6GB 附件 ZIP，建议 `client_max_body_size 6g`。
- 上传和长任务接口设置足够代理超时。
- 静态资源长缓存，`index.html` 不长缓存。
- 不在 Nginx 文件中写 API Key。

### 15.3 Docker Compose

```text
api
worker
web
```

共享卷：

```text
app_data     SQLite
uploads      上传文件
cache        OCR和模型缓存
```

约束：

- `api` 和 `worker` 使用同一后端镜像。
- 只有 `web` 暴露外部端口。
- worker 不对外暴露端口。
- API Key 通过 `.env` 注入。
- 数据卷不能位于容器临时层。
- 提供健康检查和依赖启动条件。

由于不能修改 `backend/**`，Compose 应假定主力提供 `backend/Dockerfile` 和 `python -m app.worker`。若名称不同，只在最终合并时修改 Compose 命令，不改后端实现。

## 16. 开发阶段与验收门

### 阶段 F1：工程和契约

完成条件：

- Vue 工程建立。
- 路由、Pinia、Element Plus、Axios 和 MSW 配置完成。
- 所有冻结 API 都有 TypeScript 类型和封装函数。
- Mock 可启动。

### 阶段 F2：批次和检索

完成条件：

- 上传、作业进度、批次切换完成。
- 项目、标的和主体检索完成。
- 空值和错误状态测试通过。

### 阶段 F3：五场景

完成条件：

- 五个场景页面都能使用 Mock 查询。
- 每个场景有表格、合适图表、统计口径和耗时。
- 多主体场景有输入校验。

### 阶段 F4：质量与导出验收

完成条件：

- QA 目录完整。
- 25+5 样本清单建立。
- XLSX 比较脚本可运行。
- API 冒烟和性能探针可运行。

### 阶段 F5：部署

完成条件：

- 前端生产构建成功且 Mock 关闭。
- 前端 Docker 镜像构建成功。
- Nginx 配置测试通过。
- Compose 结构完整。

### 阶段 F6：最终自测

完成条件：

- lint、unit test、build 全部通过。
- Mock E2E 通过。
- 所有页面从干净浏览器会话可操作。
- 不依赖本机绝对路径。

## 17. 自主决策规则

Codex 可以自行决定：

- 页面内部组件拆分。
- Element Plus 组件选择。
- ECharts 的二维图表细节。
- 测试 fixture 内容，只要覆盖规定边界。
- 前端 CSS 和响应式布局。
- QA 脚本内部实现。

Codex 不得自行决定：

- 修改冻结 API。
- 修改后端代码。
- 在前端重算五场景结果。
- 把金额从分改为浮点元作为 API 契约。
- 使用名称替代主体 ID。
- 省略 `batch_id`。
- 在生产构建启用 Mock。
- 用静态页面或硬编码排名冒充功能。
- 引入后端代理层掩盖接口问题。

## 18. 无后端情况下的继续策略

| 情况 | 自主处理 |
|---|---|
| 后端尚未完成 | 使用冻结 Mock 完成页面、测试和构建 |
| 某响应细节未定义 | 采用本文最保守可空类型，集中在 API adapter |
| XLSX API 尚不可用 | 使用 Mock Blob 测试下载流程，完成独立比较脚本 |
| Docker 后端镜像不存在 | 完成前端镜像和 Compose 结构，记录待接入命令 |
| Playwright 浏览器无法下载 | 完成测试代码，运行 Vitest/build，记录环境阻塞 |
| 图数据量过大 | 图只展示 TOP5/有限节点，完整数据留在表格 |
| API 超时 | 显示重试操作，不静默回退 Mock |

## 19. 最终合并准备

辅助分支交付时必须附带：

- 实际 Node/npm 版本。
- `npm install` 或 `npm ci` 命令。
- lint/test/build 结果。
- Mock E2E 结果。
- 前端路由清单。
- API 封装清单。
- Mock 场景清单。
- Docker/Nginx 验证结果。
- QA 脚本运行说明。
- 需要真实后端确认的最小字段清单。

最终联调只允许优先修改：

```text
frontend/src/api/**
frontend/src/types/api/**
docker-compose.yml
deploy/**
```

页面组件只有在真实响应无法通过 adapter 合理适配时才修改。

## 20. 合并后的统一验收流程

虽然辅助成员不能在独立开发期间运行真实后端，但必须准备以下脚本和检查单供合并时执行：

1. `docker compose build`。
2. `docker compose up -d`。
3. 等待 live/ready 健康检查。
4. 上传一个含 HTML 和附件的小型 ZIP。
5. 轮询任务直到完成。
6. 检索项目和标的。
7. 执行五个场景。
8. 下载并验证 XLSX。
9. 运行 API 性能探针。
10. 使用全新浏览器会话重复关键路径。

缺陷分级：

- P0：不能启动、不能上传、数据串批次、五场景错误、导出错误、模型不合规。
- P1：部分格式失败、性能不达标、证据缺失、页面严重不可用。
- P2：视觉、交互便利性和非必要创新。

最终合并只修 P0/P1，不新增功能。

## 21. 完成判定

只有同时满足以下条件才允许 Codex 宣布辅助方案完成：

- 所有冻结 API 已封装并有类型。
- Mock 覆盖正常、空值、失败和复杂关系数据。
- 上传、进度、质量、检索、证据、五场景和下载页面完整。
- 五场景核心统计没有在前端重算。
- 生产构建关闭 Mock。
- lint、单元测试和 build 通过。
- 关键 E2E 已执行或因明确环境原因保留为唯一阻塞。
- QA、XLSX 比较、API 冒烟和性能脚本完成。
- Dockerfile、Nginx 和 Compose 完成。
- 未修改 `backend/**` 和官方资料。
- 最终联调所需变更可以集中在 API adapter 和 Compose 中完成。

若任何一项未满足，状态必须写为“部分完成”或“阻塞”，不得把 Mock 页面可展示等同于真实系统已经验收。
