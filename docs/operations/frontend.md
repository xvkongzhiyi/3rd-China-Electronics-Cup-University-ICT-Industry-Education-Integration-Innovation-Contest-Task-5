# 前端开发与验收

```powershell
Set-Location frontend
npm ci --cache .npm-cache
npm run lint
npm run typecheck
npm run test
npm run build
npx playwright install chromium
npm run e2e
```

开发环境默认使用 MSW；业务 fixture 只存在于 `src/mocks/**`。连接真实后端时设置 `VITE_USE_MOCK=false`，页面不需要改变。所有检索/分析请求都从当前 Pinia 批次取 `batch_id`，切换批次后各页面清空局部结果并重新加载。

异常演练可在 Mock 标的名称中输入 `server-error` 或 `timeout`；非法上传使用文件名含 `invalid` 的 ZIP，分别验证 500、网络超时和 422。
