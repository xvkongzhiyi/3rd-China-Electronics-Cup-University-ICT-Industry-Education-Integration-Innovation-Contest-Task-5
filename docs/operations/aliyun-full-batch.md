# 阿里云 OCR 全量处理配置与监控

本配置来源于 80 篇同样本实验中处理墙钟时间最短的一轮，不保证是全量数据的全局最优。网页上传由用户手动发起；部署和监控配置本身不调用 OCR。

## Worker 配置

`OCR_PROVIDER=aliyun`、`MODEL_NAME=deepseek-flash`、`MODEL_MAX_CONCURRENCY=8`、`PARSER_WORKERS=2`、`PDF_OCR_WORKERS=4`、`PARSER_PREFETCH_WORKERS=1`、`ICT_OCR_INTRA_THREADS=1`。同时启用 `PIPELINE_PROFILE_ENABLED=true`、`BATCH_TELEMETRY_ENABLED=true`，采样间隔 15 秒。不要将阿里云或 DeepSeek 密钥写入报告、日志或 Git。

验证过的 80 篇批次处理 393.329 秒、记录 573 次 OCR；这不是 1000 篇的保证耗时或阿里云账单。预取可能发出额外 API 请求，最终费用以云控制台为准。全量首次解析的离线估算为 4609 次，建议保留约 6000 次可用额度；上传前要按资源包实际剩余点数重新核对。

## 自动记录位置

Worker 对每个新任务写入 Docker `cache` 卷的 `/cache/<batch_id>/`：

- `telemetry.jsonl`：配置快照、每 15 秒任务进度、文档解析状态、阶段计数、容器级 CPU 累计秒数、容器内存和缓存卷剩余空间；不含密钥和文档原文。
- `telemetry-summary.json`：任务结束后汇总公告、源文件、解析、OCR、模型 token、失败、问题码与长尾耗时。OCR/Token 数值是应用埋点，不是云厂商账单，也不是官方准确率。
- `pipeline-profile.json`：模型并发时间线及饱和占比。
- `prefetch-report.json`：预取提交、完成、缓存命中和错误数。

SQLite `extraction_run.metrics_json` 仍保留逐文件解析、逐 PDF OCR 页面耗时、模型尝试和 token 信息。任务失败时也尝试写最终汇总；如 Worker 被强制杀掉，可使用数据库事实重建，`telemetry.jsonl` 保留已落盘的采样。

服务器查看进度示例（将 `<批次ID>` 替换为实际数字）：

```sh
docker exec ict-entity-mining-worker-1 tail -n 5 /cache/<批次ID>/telemetry.jsonl
docker exec ict-entity-mining-worker-1 cat /cache/<批次ID>/telemetry-summary.json
```

不要公开原始附件、数据库或完整 `.env`。全量上传前确认服务器没有排队/运行中的其他任务；上传完成后的 API 响应给出批次 ID 和任务 ID。监控的 `server_processing_seconds` 不含浏览器传输时间。
