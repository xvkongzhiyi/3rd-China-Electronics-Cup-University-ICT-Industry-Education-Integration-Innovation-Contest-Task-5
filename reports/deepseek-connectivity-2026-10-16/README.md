# DeepSeek 新接口实际探测

测试时间：2026-10-16 13:32（北京时间）。地址：`https://cc.zhihuiapi.com/v1`，请求模型：`deepseek-v4-flash`。

| 检查 | 结果 |
|---|---|
| `/models` | HTTP 200，列表中包含 Flash 与 Pro |
| 启用思考的抽取 Schema 请求 | HTTP 503 / `model_not_found` |
| 不带思考、结构化输出参数的最小请求 | HTTP 503 / `model_not_found` |

网关提示“分组 deepseek新-claude 下模型 deepseek-v4-flash 无可用渠道”。没有启动全量复测，主服务和此前 Luna 数据保留。

- [模型列表检查](model-list.json)
- [Schema 抽取探测](schema-probe.json)
- [最小推理探测](minimal-probe.json)

记录仅含请求模型、时间、状态及已脱敏错误，没有密钥或认证文件。模型列表存在不代表实际通道可用，也不能证明底层模型身份。
