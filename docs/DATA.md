# 数据与结果文件

## 原始输入

完整官方数据和原始赛题文件不随源码上传。请从赛事授权渠道取得，保持原文件不变。

复用现有命令行 benchmark 时按以下路径放置：

```text
ICT-/
  赛题五.基准测试数据_html (4).zip
  datasets/
    attachments.zip
  backend/
```

HTML ZIP 名称可以变化，但仓库根目录中应只有一个名称含 `html` 的 ZIP。附件 ZIP 的内容保持原样，改名为 `attachments.zip` 仅为配合工具路径。网页上传不要求本地文件采用上述名称。

| 输入 | 已审计规模 | SHA-256 |
|---|---:|---|
| HTML 外层 ZIP | 1,038 份公告 | `a99068d7a577c1d649b7b05965bfe39c229cc0e7a043aeaf0ea2740a609c113f` |
| 附件外层 ZIP | 970 个按公告 UUID 对应的附件 ZIP，约 3.55 GB | `6208a652768715847e37877dd197b9fb897d7c5d9c017c1e35e1be81ae42d322` |

68 份公告没有附件包。所有附件与 HTML 按公告 UUID 配对，解包后共核对 14,271 个原文及附件叶文件；外层两个容器另计。文件类型按魔数识别，扩展名可能不可靠。

## 仓库中的结果

`reports/baseline-2026-10-16/` 是冻结的历史自测快照，包含：

- `results.xlsx`：总表 1,849 行、标的表 6,853 行、投标人表 5,984 行。
- `summary.json`：模型、源码版本、测试范围及汇总结果。
- `full-input-manifest.json` / `cold100-input-manifest.json`：全量与固定 100 份 UUID 清单。
- `dev12-quality.json`：经过迭代的开发回归，不是独立验证成绩。
- `source-consistency.json` / `heldout36-source-consistency.json`：HTML 已披露正向事实核验。
- `engineering-audit.json`：处理完成、来源注册与批次隔离审计。
- `cold100-report.json` / `browser-render-traces.json`：冷启动与浏览器计时。
- `scenarios-report.json`：对数据库中事实的五场景计算校验汇总。
- `tests.xml`：113 项测试的历史验收记录。

这些文件用于审阅已有证据。完整来源参考、所有逐条图计算对比、历史失败运行、缓存和数据库保留在原环境，未把数十 MB 的重复实验产物全部提交到 Git。

导出表不包含证据文件本体，单独取得 XLSX 不能恢复完整证据 API；恢复服务还需要相应数据库和上传原件。

## 小型测试夹具

`backend/tests/fixtures/` 保留解析与导出测试所需的少量 HTML、图片、标准表格和扫描参考。它们是自动化测试的输入，不能当作完整比赛数据集或独立准确率评估集。
