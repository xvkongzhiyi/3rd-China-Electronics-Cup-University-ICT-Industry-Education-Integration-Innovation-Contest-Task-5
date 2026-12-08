# 独立质量验收

本目录只保存样本编号、人工期望、检查清单和只读验收工具，不复制或改写官方数据。

## 环境

```powershell
python -m venv .qa-venv
.\.qa-venv\Scripts\python.exe -m pip install -r qa/requirements.txt
```

## 常用命令

```powershell
# API 冒烟（可选提供两份小型 ZIP，脚本会上传并轮询）
.\.qa-venv\Scripts\python.exe qa/scripts/api_smoke.py --base-url http://localhost/api/v1 --html-zip sample-html.zip --attachment-zip sample-attachments.zip

# 标准导出核验；reference 只读
.\.qa-venv\Scripts\python.exe qa/scripts/compare_xlsx.py --actual result.xlsx --reference 输出标准样例表.xlsx

# 五场景延迟探针
.\.qa-venv\Scripts\python.exe qa/scripts/performance_probe.py --base-url http://localhost/api/v1 --batch-id 1 --purchaser-id 101 --supplier-ids 201 202 --runs 20
```

脚本以非零退出码表示验收失败。不要把密钥、真实上传包、导出工作簿或性能原始响应提交到 Git。
