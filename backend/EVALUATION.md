# 按官方公开规则测试

仓库整理说明：本文保留各轮实验顺序和历史路径。当时的冻结基线见 [reports/](https://github.com/xvkongzhiyi/3rd-China-Electronics-Cup-University-ICT-Industry-Education-Integration-Innovation-Contest-Task-5/blob/a2c6c3c86649ce55174953a6b283affbe2a1f982/reports/baseline-2026-10-16/README.md)，完整评分表与当前未完成项见 [当前状态](https://github.com/xvkongzhiyi/3rd-China-Electronics-Cup-University-ICT-Industry-Education-Integration-Innovation-Contest-Task-5/blob/a2c6c3c86649ce55174953a6b283affbe2a1f982/docs/STATUS.md)。2026-10-16的新网关真实推理未成功，不存在DeepSeek全量成绩。

之前提出的“自建分层标注集、逐字段 precision/recall”是开发诊断建议，不是官方提供的评测脚本。当前仓库没有官方隐藏测试答案、官方逐字段匹配实现或其他队伍成绩，不能完整复现官方最终评分。

## 已知官方标准与实现

依据项目根目录原始赛题 PDF 第 6–11 页，以及格式补充、标准样例表和 FAQ。原始赛题 SHA-256：`2a388fe1ddebf84c62dfd0e6cbdb77203a8d6ff2284c5aab9696a2877c4be069`。

| 官方要求 | 本次测试实现 | 尚缺的官方条件 |
|---|---|---|
| 原文、附件各 5 分；7 字段能力最高 10 分 | 记录来源覆盖和三表蓝色字段，校验列序、颜色和公式安全；不把非空率当提取率 | 覆盖能力的最终人工验收 |
| 准确性＝准确率×0.4＋精确率×0.3＋召回率×0.3，按排名赋分 | 支持导入正式评测产生的三项指标并计算已公布公式；缺少时输出 null | 隐藏答案、逐字段/记录匹配实现、准确率的精确定义及参赛队排名 |
| 总解析/抽取耗时÷公告数，包含附件 | 新增 `import_completed_at`，从双输入落盘后开始，包含压缩包检查、排队、OCR、模型与入库；终点是全部结果提交数据库 | 命题方统一平台的正式计时 |
| 五场景与官方基准对比，不一致即未实现 | 支持输入固定查询参数和期望结果，同一场景任一用例不一致则该场景失败；未提供基准则待评 | 官方五场景基准结果 |
| 五场景前端请求到渲染完成的平均时间 | 只接受浏览器 performance 起止记录，分别取五场景平均再等权平均；完整渲染＜1秒为最高档 | 方案02前端和真实浏览器记录；后端 HTTP 毫秒数不替代该值 |
| 官方评分数据约100篇、不公开 | 固定选取100篇公开数据预演，排除先前25+5篇 | 官方隐藏的100篇，不把公开预演当正式成绩 |

校内赛参考分值为任务一40、任务二25、任务三25、材料演示10；决赛小组赛为40、20、20、20。详细分项在 `app/evaluation/official.py` 中记录。**没有其他队成绩时不计算准确性/速度排名分，不凭运行成功自行给出总分。**

## 当前模型与待切换配置

当前实际调用 `gpt-5.6-luna / xhigh`、Codex CLI、16路模型并发、8路前台解析和6路附件预解析，`MODEL_EVALUATION_PROXY_FOR=deepseek-v4-flash`。proxy 仅说明本轮用于预演待接入接口的业务流程，不表示两个模型准确率、视觉能力、速度或成本等价。Luna 不接收“假装自己是 DeepSeek”的身份提示。

用户指定的第三方地址由 `https://cn.zhihuiai.top/v1` 更新为 `https://cc.zhihuiapi.com/v1`，模型名保留截图中的 `deepseek-v4-flash`，密钥只保存在服务器 `.private/model-profiles.json`。目录700、文件600，Git、Docker上下文和交付包均排除。早期仅查询 `/models`；2026-10-16已尝试实际抽取请求和最小请求，均返回503“无可用渠道”，没有完成目标模型推理或全量复测。接口返回模型名只证明列表中存在该别名，不能独立验证背后的权重、版本和参数规模。

`competition_model_compliant` 需要系列名称与 `MODEL_COMPLIANCE_VERIFIED=true` 同时满足；没有核验赛事模型资源、版本/规模与来源前保持 false。此标记只是工程核验声明，不能替代组委会正式认可。

[DeepSeek 官方模型说明](https://api-docs.deepseek.com/quick_start/pricing/)当前已提示旧 Flash 名称可能路由到更新版本；因此不根据截图或别名虚报具体模型版本。第三方网关的版本、JSON模式、视觉和思考参数仍需实际切换验收。预配目标使用 JSON object 模式＋完整 Schema 提示＋本地严格校验，thinking enabled/high；视觉暂关闭，待确认网关实际支持后再启用。这个差异也意味着必须重新跑扫描样本。[OpenAI 官方 Luna 模型页](https://developers.openai.com/api/docs/models/gpt-5.6-luna)列有 xhigh 支持，服务器真实调用日志也已记录该强度。

```bash
.runtime/bin/python tools/model_profile.py list
# 只查询模型列表，不触发推理：
.runtime/bin/python tools/model_profile.py check deepseek-v4-flash
# 仅在用户决定正式切换后执行，工具不会自动切换：
.runtime/bin/python tools/model_profile.py activate deepseek-v4-flash
.runtime/bin/python tools/restart_services.py
```

## 固定100篇预演

```bash
.runtime/bin/alembic upgrade head
.runtime/bin/python tools/run_official_rehearsal.py --count 100 --prepare-only
.runtime/bin/python tools/run_official_rehearsal.py --count 100 \
  --manifest artifacts/luna-xhigh-100/input-manifest.json
```

`artifacts/luna-xhigh-100/` 保存输入 UUID 清单与哈希、上传响应、进度、实际三表和报告。选样只按固定种子哈希，不使用系统输出挑选“容易通过”的公告。每次新上传创建独立批次；中断后用 `--batch-id ID --manifest 原清单` 恢复监控，不重复上传或自动重试以美化首次成绩。

报告同时保留附件失败、OCR/候选裁剪和公告失败。只有查询及 XLSX 下载都实际成功才标注结果可用；前端渲染另行验证。旧25+5篇保留为 medium 历史记录，不和 xhigh 预演混成一个效果指标。未跑完时只报告进度，不提前报告成功。

这100篇没有完整标注答案，能够验证流程、格式、计时和故障覆盖，不能证明 xhigh 准确率更高。历史 medium 与本轮 xhigh 使用不同样本，不能把耗时差直接归因于思考强度。后续实际 DeepSeek 比较应复用同一清单、新标签与独立批次，并保持代码和输入/视觉能力一致；不能从 Luna 的成绩推算 DeepSeek 的成绩。

若首次预演出现失败，先保存原始报告，再对失败案例另建回归批次。校验改进只同时反馈更多错误，不放松原文名称或证据约束；失败回归不算新的独立验证集，也不覆盖首轮100篇成绩。

## 2026-10-15 已完成的原文核对质量自测

首轮100篇中的12篇按固定种子抽样，先核对原始HTML和成交报价PDF/Word内嵌图片，再冻结参考答案并读取批次4的持久化输出。参考SHA-256：`e63863e1d39e35a89116c2d09cf7e4c0c9e9429d46bcc21d9647fe7169b0a933`。参考由助手依原文整理，尚无独立人工复核，不是官方金标。

- 12篇中10篇运行完成、2篇失败；9篇具有明确实际成交清单，共124行、765个非空可评分字段事实。其余3篇名称空缺、折扣或单价口径单列，采购人、供应商、包号仍评分。
- 实际匹配38行、漏86行；7字段TP=212、FP=0、FN=553，召回27.71%、F1=43.40%。**100%精确率仅适用于明确成交清单范围内的已提取字段，不含单列的折扣/单价误分类，更不是整体准确率。**
- 两篇整篇失败导致81行、514字段漏提；成功且口径明确的7篇仍漏5行、4个价格字段，条件召回84.46%、F1=91.58%。不能剔除失败后只报后者。
- 另有4个匹配行缺数量单位；湛江366万元折扣前计价基数被标成实际成交明细；彩票终端两个单价被当包成交金额及实际成交行。
- 本样本抽中首轮100篇全部4个失败中的2个，且失败项目明细很多，不能把小样本27.71%召回或43.40%F1外推全量/官方分数。五场景独立结果质量仍未评。

`artifacts/quality-eval-v1/` 保存冻结清单、参考及原文来源、只读预测快照、完整错例、可读HTML报告及评测XLSX。`tools/evaluate_quality_v1.py` 可离线复算。价格以分精确比较；原文未知空值不加分；窗帘分项最终价格未明不打价格分，两种已公布数量口径均接受。该轮未重新生成模型结果、未基于本次错例调参，未调用DeepSeek推理。

## 2026-10-16 代码修复与同批质量回归

在保持 `gpt-5.6-luna / xhigh` 的条件下修复叶表解析、主公告候选保留、成交表逐行恢复与行级证据绑定、单价/折扣计价隔离、千位数量、币种与单位、服务范围误当名称等问题。没有加入评测UUID或答案到生产抽取代码。

保留批次4与首次修复批次6，最终完整新跑批次7，应用代码提交 `99b315d27fe586c4e52c63ef7a748384118e7bff`、提示版本v4，64项测试通过。批次7的12篇全部完成，实际成交行124/124、漏行0、多行0；7字段TP=761、FP=0、FN=4，精确率100%、召回99.48%、F1=99.74%。采购人12/12、包-中标供应商16/16、明确成交金额13/13、公开包-投标人50/50均匹配。数量单位没有剩余差异。特殊折扣与单价记录隔离检查通过。

剩余4个价格字段：青岛注塑成型机和金属增材设备单价；越秀健康档案事中质控功能新增的单价、总价。没有把多次运行的最佳字段拼成一份结果。总耗时214.005秒，17.834秒/篇，团队服务器、包含附件及队列，不是官方平台速度分。

参考v1有3处千位逗号数量解析错误，原文分别为1,200、2,000、1,000。保留原版，新建带逐条修订记录的v1.1（SHA256 `c0c2e06d0288c9ccf93b0a6d3c1fc67437e1991b3e903aa73db3759581eb2e03`），在最终重跑前冻结；前后均用v1.1复算。这些修订不改变原批次4和批次6的TP/FP/FN。原基线仍为43.40% F1。

**99.74%是同批样本的开发回归F1，不是独立验证、全量准确率、官方分数或DeepSeek预估。** 本轮尚未补齐独立新样本质量、五场景独立基准或Docker/正式合规模型验收。报告及全部剩余错例在 `artifacts/luna-xhigh-quality-repaired-v2/comparison.html`，独立事实复算和API/三表核验在同目录 `verification.json`。三表16/124/53行，原始预测、v1/v1.1参考、两轮回归均保留。

## 有官方参考后如何接入

```bash
.runtime/bin/python tools/evaluate_official.py --batch-id 4 \
  --official-metrics /private/reference/metrics.json \
  --reference-xlsx /private/reference/answers.xlsx \
  --scenario-reference /private/reference/scenarios.json \
  --browser-traces /private/reference/browser-traces.json \
  --output artifacts/official-reference-comparison.json
```

各参考参数均可省略，缺少的部分保持未评。不能把当前系统自己的 XLSX 或另一份 Luna 输出当作官方答案。

- `metrics.json`：正式评测产生的 `accuracy`、`precision`、`recall`，均为0到1；程序只应用公开权重，不自定义官方三个指标的算法。
- `answers.xlsx`：标准三表。当前只提供**蓝色字段整行精确比对诊断**，忽略行序和灰色字段、保留重复行/原始名称/金额。该诊断明确不冒充未公开的官方记录匹配算法，不转换成官方准确率。
- `scenarios.json`：`{"provenance":"参考来源","cases":[...]}`；每例含 `case_id`、`scenario`（S1到S5）、`expected_data`。S1/S2提供 `purchaser`，S3提供 `supplier`，S4/S5提供 `suppliers` 名称数组。程序在选定批次精确解析主体，再比较完整业务数据，排除数据库内部ID与计时，保留排名顺序及数值。官方参考若使用其他结构，需先明确字段映射，不能模糊匹配掩盖差异。
- `browser-traces.json`：数组；每条含 `source="browser-performance"`、`scenario`、同一浏览器 performance 时钟的 `request_started_ms`、`render_completed_ms`。渲染结束应由前端结果及图表实际完成后标记；缺一个场景不出完整查询效率分。

参考文件SHA-256写入报告，便于复核来源。工具不生成伪造的官方参考文件，也不拿自己输出与自己比较后宣称通过。

## 2026-10-16 全量最终验收入口

以DELIVERY.md和artifacts/final-delivery/index.html为当前结果，前文12份99.74%等为保留的历史回归。当前全量1038份完成；开发12份F1 100.00%；全量HTML正向事实22405/22457；冻结36份512/517；真实图查询6153例通过。最终冷启动4.937秒/篇，100份全部成功。标的价格按官方FAQ保留原始全部有效小数，不先四舍五入成分。所有这些均不冒充官方隐藏金标成绩。
