# 行业数据智能实体挖掘与关系建模系统（前端原型）

> 第一次作业，原型提交。

本仓库包含系统的前端原型，用于展示行业数据接入、检索、关系分析与运行质量监控等核心交互流程。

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

## 环境要求

- Node.js 22 或更高版本
- npm

## 本地运行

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
