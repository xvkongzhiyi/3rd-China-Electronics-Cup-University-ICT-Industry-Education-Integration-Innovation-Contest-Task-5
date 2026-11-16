# 工具导航

从 `backend/` 运行，确保使用项目虚拟环境；导入 `app` 的脚本使用 `PYTHONPATH=. python tools/<name>.py`。服务的通用手动启动方式见 [根 README](../../README.md)，无需运行历史实验脚本。

## 通用入口

| 工具 | 用途与前提 |
|---|---|
| `model_profile.py` | 从 `.private/model-profiles.json` 列出、检查或显式激活配置；不输出密钥，activate 后需要重启服务 |
| `probe_model_inference.py` | 对配置中的 HTTP 模型做一次真实推理与 Schema 检查；不会启动全量批次 |
| `launch_model_comparison.py` | 全量或固定100份隔离复测；要求近期 Schema 探测成功、源码已提交和原始数据可用 |
| `run_benchmark.py` | 对已运行的 API/worker 上传 smoke、dev、validation 或全部 baseline 输入，保存三表和报告 |
| `run_official_rehearsal.py` | 冻结清单预演，记录计时和可下载/可查询状态；未提供官方答案时不授准确性分数 |
| `evaluate_official.py` | 使用外部提供的官方指标或答案做公开口径计算，不自行补造官方匹配算法 |
| `verify_outputs.py` | 对已有批次检查导出、数据与接口，按实际 batch_id 使用 |
| `verify_real_scenarios.py` | 读取指定数据库，独立构造图算术期望后调用 API；不验证上游事实准确性 |
| `check_html_source_facts.py` | 使用事先冻结且哈希核对的来源参考检查正向事实；不是全量精确率/召回率 |
| `capture_quality_predictions.py` / `evaluate_quality_v1.py` | 保存只读预测并对已有开发参考复算；依赖原环境的标注参考文件 |

## 服务器维护

`start_services.py`、`restart_services.py`、`restart_api_only.py`、`graceful_worker_stop.py` 维护原服务器上本项目自己的 PID 文件与检查点。默认使用 `.runtime`、18081端口及原环境代理约定；其他环境推荐按 README 手动启动并自行管理进程。

SSH/SFTP 工具 `remote.py`、`tunnel.py` 和 `fetch_quality_sources.py` 只从环境读取密码。先安装 `python -m pip install -e '.[ssh]'`，再设置 `ICT_SSH_HOST`、`ICT_SSH_PORT`、`ICT_SSH_USER` 和 `ICT_SSH_PASSWORD`；不要在终端记录、Git 或 README 中写真实凭据。`tunnel.py` 的7890反向代理及18081正向转发适用于原开发流程，启动前确认端口可用。

## 历史实验与诊断

`activate_*`、`start_*baseline*`、`start_clean_full_v6.py`、`launch_refinement.py`、`promote_validated_batch.py`、`refresh_legacy_sources.py`、`stop_*`、`build_final_report.py`、`update_delivery_docs.py` 和部分 `inspect_*` / `debug_*` 脚本记录了原开发环境的实验过程。它们可能引用特定批次10、原数据库、固定历史标签、已冻结参考、服务器路径或本地工具。

这些脚本保留用于审计和追溯，不属于新环境的一键安装步骤，也不应逐个直接执行。迁移时先读参数和前置条件，保留历史输出；不要覆盖原预测或挑选更好的一轮冒充同口径比较。仓库仅包含精简报告，完整 `artifacts/` 依赖需要从原工作环境另行取得。
