# 模型配置与对比复测

## 实际状态

2026-10-16 保存的全量基线使用 `gpt-5.6-luna / xhigh`，通过原环境的 Codex CLI 调用，未运行本地 GPT 权重。

DeepSeek 目标为 `deepseek-v4-flash`。此前网关和后来提供的 `https://cc.zhihuiapi.com/v1` 均能返回模型列表，但真实推理返回 `HTTP 503 / model_not_found`，提示密钥所属分组无可用渠道。最小请求与启用思考、结构化输出的请求均未成功；因此没有启动 DeepSeek 全量批次。记录见 [接口报告](../reports/deepseek-connectivity-2026-10-16/README.md)。

网关别名和返回的模型名称不能独立证明底层权重、版本、规模或赛事认可。赛事要求的 Qwen/DeepSeek 来源尚未完成核验，`MODEL_COMPLIANCE_VERIFIED` 保持 false。

## OpenAI 兼容 HTTP 接口

在未提交的 `backend/.env` 中配置：

```dotenv
MODEL_PROVIDER=openai_compatible
MODEL_FAMILY=qwen_or_deepseek
MODEL_NAME=deepseek-v4-flash
MODEL_VERSION=gateway-alias-unverified
MODEL_PARAMETER_SCALE=unverified
MODEL_BASE_URL=https://cc.zhihuiapi.com/v1
MODEL_API_KEY=本地填写真实密钥
MODEL_RESPONSE_FORMAT=json_object
MODEL_THINKING_ENABLED=true
MODEL_REASONING_EFFORT=high
MODEL_MAX_OUTPUT_TOKENS=32768
MODEL_TIMEOUT_SECONDS=600
VISION_ENABLED=false
MODEL_EVALUATION_PROXY_FOR=
MODEL_COMPLIANCE_VERIFIED=false
```

上述地址是本次测试目标，当前并非可用服务的承诺。项目向 `/chat/completions` 发送请求；JSON object 模式会附带完整 Schema 提示，再执行本地严格校验。思考模式会传递 `thinking.type=enabled` 和 `reasoning_effort`，需由目标接口实际支持。未验证图像能力前不启用 `VISION_ENABLED`；仍会执行本地 OCR。

接口参数、实际模型、视觉能力和并发发生变化后，必须重新验证抽取效果与速度。Luna 的结果不能作为 DeepSeek 的预估成绩。

## Codex CLI 模式

仅适用于具备相应登录、模型权限和额度的开发环境：

```dotenv
MODEL_PROVIDER=codex_cli
MODEL_FAMILY=openai_codex
MODEL_NAME=gpt-5.6-luna
MODEL_VERSION=gpt-5.6-luna-alias
MODEL_PARAMETER_SCALE=closed-weight-not-disclosed
MODEL_BASE_URL=codex://cli
CODEX_BINARY=codex
MODEL_REASONING_EFFORT=xhigh
MODEL_TIMEOUT_SECONDS=600
MODEL_EVALUATION_PROXY_FOR=deepseek-v4-flash
VISION_ENABLED=true
MODEL_COMPLIANCE_VERIFIED=false
```

`CODEX_BINARY` 需指向已安装且已登录的可执行程序。模型名称、权限和 CLI 参数以实际环境为准；这里记录的是已完成基线的配置，不保证其他账号可调用。代理字段 `MODEL_EVALUATION_PROXY_FOR` 只标记开发阶段拟切换的目标，不宣称两种模型能力等价。

## 私有配置档案与实际接口探测

可直接使用 `.env`；需要使用配置切换和隔离对比工具时，额外准备私有档案：

```bash
cd backend
mkdir -p .private
chmod 700 .private
cp model-profiles.example.json .private/model-profiles.json
chmod 600 .private/model-profiles.json
# 编辑私有 JSON：填写实际接口、密钥与模型声明

PYTHONPATH=. python tools/model_profile.py list
PYTHONPATH=. python tools/model_profile.py check deepseek-v4-flash
PYTHONPATH=. python tools/probe_model_inference.py
```

`check` 只检查模型列表；`probe_model_inference.py` 会调用一次真实推理并验证抽取 Schema。探测不修改主服务，日志不打印密钥和响应正文。需要排查参数兼容时可运行 `--no-thinking --minimal`，但最小请求成功仍不能替代完整 Schema 探测。

## 冻结输入的隔离复测

先准备 [原始数据](DATA.md)，并提交本地源码；工具通过 Git 快照创建独立运行目录，不复制旧解析缓存、Luna 响应或旧数据库。先通过十分钟内的实际 Schema 探测，再执行：

```bash
cd backend
PYTHONPATH=. python tools/launch_model_comparison.py \
  --profile deepseek-v4-flash --scope full \
  --tag deepseek-full-001 --port 18086
```

固定 100 份冷启动需单独运行，建议在全量任务结束后启动，避免资源争用影响计时：

```bash
PYTHONPATH=. python tools/probe_model_inference.py
PYTHONPATH=. python tools/launch_model_comparison.py \
  --profile deepseek-v4-flash --scope cold100 \
  --tag deepseek-cold100-001 --port 18087
```

每次使用新 tag，不能覆盖历史结果。结果位于 `backend/artifacts/<tag>-runtime/`，其中 `run-state.json` 记录进程、源码和输入哈希；运行目录中的 `backend/artifacts/<tag>/` 保存进度、三表和报告。推理配置中的密钥只进入权限为 600 的运行时 `.env`。工具不会把主服务自动切换到尚未评估的新数据。

固定清单随仓库保存在 `reports/baseline-2026-10-16/`；也可传 `--manifest /absolute/path/to/manifest.json`。全量和固定 100 份清单分别要求 1,038 和 100 个 UUID，保持与已有基线一致。完整质量复算还依赖原环境保存的来源标注与参考文件，详见 [工具导航](../backend/tools/README.md)；不能仅凭完成率宣称效果保持。
