# 行业数据智能实体挖掘与关系建模系统

> 第一次作业，原型提交。

本仓库包含系统的前端原型，以及规格驱动实现的后端代码与单元测试，用于完成行业数据接入、抽取、检索、关系分析与运行质量监控等核心流程。

## 项目结构

- 仓库根目录：Vue 3 前端原型
- `backend/`：FastAPI 后端、数据库迁移、处理工具与单元测试

## 主要功能

- 评审登录与会话状态管理
- 数据批次接入与任务进度查看
- 项目及标的数据检索
- 供应商、投标人和采购人关系洞察
- 数据处理质量与运行状态展示
- 内置 Mock 数据，便于独立演示原型

## 技术栈

- Vue 3 + TypeScript
- Vite
- Element Plus
- Pinia + Vue Router
- ECharts
- Vitest + Playwright
- MSW（Mock Service Worker）

## 前端环境要求

- Node.js 22 或更高版本
- npm

## 前端本地运行

```bash
npm ci
npm run dev
```

启动后访问 `http://localhost:5173`。开发环境默认启用 Mock 数据，无需启动后端即可体验主要页面。

## 常用命令

```bash
npm run lint       # 代码检查
npm run typecheck  # TypeScript 类型检查
npm run test       # 单元测试
npm run build      # 生产构建
npm run e2e        # 端到端测试
```

如需连接真实后端，请在本地环境配置中设置 `VITE_USE_MOCK=false`，并通过 `VITE_API_BASE_URL` 配置对应的 API 地址。

## 后端本地运行与测试

后端要求 Python 3.10 或更高版本。首次运行时在 `backend/` 目录安装依赖：

```bash
cd backend
python -m venv .venv
python -m pip install -e ".[dev]"
python -m pytest tests
```

环境变量示例见 `backend/.env.example`，后端的详细启动、部署和验收说明见 `backend/README.md`。
