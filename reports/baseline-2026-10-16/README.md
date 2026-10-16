# 冻结的 Luna 自测基线

实际模型：`gpt-5.6-luna / xhigh`。公开数据1,038份，原开发仓库源码修订 `73da4a68aa1b7e2da870bef98dea255154d7a445`。官方成绩未评，不将下列指标换算为赛事总分。

| 文件 | 用途 |
|---|---|
| [summary.json](summary.json) | 汇总、模型、来源版本及测试限制 |
| [results.xlsx](results.xlsx) | 总表1,849行、标的表6,853行、投标人表5,984行 |
| [full-input-manifest.json](full-input-manifest.json) | 全量1,038份冻结输入清单 |
| [cold100-input-manifest.json](cold100-input-manifest.json) | 固定100份冷启动清单 |
| [dev12-quality.json](dev12-quality.json) | 12份开发回归字段结果及计分范围 |
| [source-consistency.json](source-consistency.json) | 全量HTML已披露事实一致性与差异 |
| [heldout36-source-consistency.json](heldout36-source-consistency.json) | 冻结36份HTML事实核验 |
| [engineering-audit.json](engineering-audit.json) | 完成率、文件注册、证据和批次隔离 |
| [cold100-report.json](cold100-report.json) | 固定100份真实冷启动和导出检查 |
| [browser-render-traces.json](browser-render-traces.json) | 浏览器请求到渲染计时 |
| [scenarios-report.json](scenarios-report.json) | 五场景数据库计算对照汇总 |
| [precision-reconciliation.json](precision-reconciliation.json) | 原始价格到导出的精度核对 |
| [model-count-stability.json](model-count-stability.json) | 多次模型输出数量差异，数量不代表正确性 |
| [source-difference-notes.json](source-difference-notes.json) | 严格名称差异的来源核对记录 |
| [tests.xml](tests.xml) | 历史113项测试结果 |
| [openapi.json](openapi.json) | 当时API契约快照 |

这些 JSON 的数字、源码哈希和原运行路径保持原记录；未为仓库展示重新计算得分。完整逐条场景期望/实际输出、来源金标、缓存、原文和数据库保留在原工作环境，本目录只保存精简证据。有关范围和限制见 [当前状态](../../docs/STATUS.md)。
