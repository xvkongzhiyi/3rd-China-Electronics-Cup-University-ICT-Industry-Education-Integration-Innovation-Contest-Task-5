# 云 OCR 接入与单页测试

默认 `OCR_PROVIDER=local`，继续使用原来的 RapidOCR，不会调用云 API。只有显式选 `aliyun` 或 `tencent` 才发送扫描页图片；可复制文字的 PDF 页面仍走本地文字解析。阿里云使用 OCR 统一识别 `RecognizeAllText(Type=Table)`，腾讯云使用表格识别 V3 `RecognizeTableAccurateOCR`。

在 `backend/` 目录安装可选 SDK：

```sh
python -m pip install -e '.[cloud-ocr]'
```

在**未跟踪的** `backend/.env` 中追加以下配置。把占位符替换为自己的密钥，绝不要把填好密钥的文件发到聊天、上传 GitHub，或写进 `.env.example`。已有的 `MODEL_API_KEY` 属于大模型，不能用来存 OCR 密钥。

如果使用项目的 Docker Compose 部署，实际应填写的是**仓库根目录** `.env`（由 `deploy/.env.example` 复制而来），不是 `backend/.env`；镜像已包含两家 OCR SDK，Compose 会把这些变量传给 API 和 worker。两种运行方式只需填写各自使用的那一份私有 `.env`。

```dotenv
OCR_ENABLED=true
OCR_PROVIDER=local
OCR_TIMEOUT_SECONDS=30
OCR_FALLBACK_LOCAL=false
ALIYUN_OCR_ACCESS_KEY_ID=替换为阿里云AccessKeyID
ALIYUN_OCR_ACCESS_KEY_SECRET=替换为阿里云AccessKeySecret
TENCENT_OCR_SECRET_ID=替换为腾讯云SecretId
TENCENT_OCR_SECRET_KEY=替换为腾讯云SecretKey
TENCENT_OCR_REGION=ap-guangzhou
```

测试阿里云时将 `OCR_PROVIDER=aliyun`，测试腾讯云时将 `OCR_PROVIDER=tencent`；两者不要同时设置。`TENCENT_OCR_REGION` 是 API 请求地域，并非服务器所在地域。香港服务器仍可选择 `ap-guangzhou`；不要不经核算就选择境外 API 地域，因为计费规则可能不同。首次对比保持 `OCR_FALLBACK_LOCAL=false`，以免云接口失败后偷偷使用本地 OCR，导致速度和质量结论失真。

**不要在填好密钥后直接启动全量处理。** 一个扫描 PDF 可能触发多次云 OCR 调用，应先运行下面的单页探针。探针失败时，错误只包含异常类别和提供商错误码，不包含密钥、图片或响应正文。

2026-10-17 首轮单页测试曾返回：

| 提供商 | 错误码 | 含义与处理 |
| --- | --- | --- |
| 阿里云 | `noPermission` | 官方错误码表解释为子账号或角色未授权。由主账号给当前 AccessKey 对应的 RAM 用户授予 `ocr:RecognizeAllText`（资源 `*`）权限；服务未开通是另一错误码 `ocrServiceNotOpen`，不要混为一谈。 |
| 腾讯云 | `FailedOperation.UnOpenError` | 官方说明为服务未开通，且该错误码不计费。进入与当前 SecretId 所属主账号相同 APPID 的文字识别控制台，确认 OCR 服务已开通、表格识别 V3 可用；若使用子账号，同时检查其 OCR 权限。购买资源包不等同于确认服务已经开通。 |

先在两家控制台解决以上状态，再重新做单页试调用；不要在错误未解除时运行全量任务。[阿里云错误码](https://help.aliyun.com/zh/ocr/developer-reference/api-ocr-api-2021-07-07-errorcodes)、[阿里云接口 RAM 权限](https://help.aliyun.com/zh/ocr/developer-reference/api-ocr-api-2021-07-07-recognizealltext)、[腾讯云开通指引](https://cloud.tencent.com/document/product/866/50069)、[腾讯云账号权限](https://cloud.tencent.com/document/product/866/36470)、[腾讯云错误码计费说明](https://cloud.tencent.com/document/product/866/45470)。

权限和服务调整后的同页复测中，腾讯云表格 V3 成功返回 20 条片段（其中 19 条表格行、17 条产品行），本机探针总耗时 2872 毫秒；个别单元格存在错位。阿里云适配器此前只接受 `Code=200`，但官方文档说明成功时不返回 `Code`；修正并补充离线测试后，在同一图片上实测成功，返回 20 条片段（其中 19 条表格行、17 条产品行），总耗时 2762 毫秒。本页阿里云表格字段整体较完整，但也有数字和单位误识，且同时返回整页扁平化文本与表格行，后续模型输入应避免重复。以上均是各一次、同一图片的 OCR API 探针，不是全公告处理耗时或总体准确率/召回率；不能据此确定正式选型。

建议先选择同一份扫描图像或 PDF 的同一页，在 `backend/` 目录各执行一次，人工核对 OCR 文本和表格单元格。云命令会真实调用接口，可能消耗免费额度或产生费用：

```sh
python tools/probe_cloud_ocr.py data/sample.pdf --page 1 --provider local
python tools/probe_cloud_ocr.py data/sample.pdf --page 1 --provider aliyun --confirm-billable --output data/aliyun-probe.json
python tools/probe_cloud_ocr.py data/sample.pdf --page 1 --provider tencent --confirm-billable --output data/tencent-probe.json
```

探针只打印耗时、数量和安全错误码，不打印密钥；使用 `--output` 才会保存识别内容，建议放在已被 Git 忽略的 `backend/data/`。如需生产中云故障自动回退本地，再设置 `OCR_FALLBACK_LOCAL=true`；回退会在 warnings 与 metrics 中明确标记。PDF 长页并行时应考虑腾讯云表格 V3 的默认 2 次/秒调用限制，不要直接把 `PDF_OCR_WORKERS` 大幅调高。

当前实现的自动化测试使用模拟响应，不会联系云服务。实际密钥权限、可用额度、端到端速度和准确率须通过上述单页探针再验证。官方接口文档：[阿里云统一识别](https://help.aliyun.com/zh/ocr/developer-reference/api-ocr-api-2021-07-07-recognizealltext)、[腾讯云表格识别 V3](https://cloud.tencent.com/document/product/866/86721)。
