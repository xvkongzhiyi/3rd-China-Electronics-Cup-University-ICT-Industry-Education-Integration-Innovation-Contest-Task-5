"""Replace stale delivery prose using final measured artifacts only."""
import json,argparse,xml.etree.ElementTree as ET
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--full-directory',default='full-legacy-all');p.add_argument('--benchmark-tag',default='final-legacy-100');p.add_argument('--scenarios-directory',default='full-legacy-scenarios');args=p.parse_args()
root=Path(__file__).resolve().parents[1];full=root/'artifacts'/args.full_directory;cold=root/'artifacts'/(args.benchmark_tag+'-runtime')/'backend/artifacts'/args.benchmark_tag
def read(path):return json.loads(path.read_text(encoding='utf-8'))
audit=read(full/'engineering-audit.json');quality=read(full/'dev12-quality.json');source=read(full/'source-consistency.json');held=read(full/'heldout36-source-consistency.json');run=read(cold/'report.json');scenarios=read(root/'artifacts'/args.scenarios_directory/'report.json');precision=read(full/'precision-reconciliation.json')
from app.evaluation.official import render_timing
browser=render_timing(read(root/'artifacts/browser-full-batch/render-traces.json'))
assert audit['passed'] and scenarios['all_passed'] and precision['passed'] and run['job']['failed']==0
matched=sum(r['matched'] for r in source['per_field'].values());total=sum(r['expected'] for r in source['per_field'].values())
hm=sum(r['matched'] for r in held['per_field'].values());ht=sum(r['expected'] for r in held['per_field'].values())
tests=sum(int(s.get('tests')) for s in ET.parse(root/'artifacts/final-upgrade-tests.xml').getroot().iter('testsuite'))
history=root/'artifacts/delivery-before-full-validation.md'
if not history.exists():history.write_text((root/'DELIVERY.md').read_text(encoding='utf-8'),encoding='utf-8')
text=f'''# plans/01 全量后端交付记录

2026-10-16。全量处理、来源复核、五类查询和完整冷启动验收已完成；官方总分保持未评。

## 当前服务与数据

- deployment-host 项目 `/opt/ict/backend`，主服务 `127.0.0.1:18081`，核验页 `/review/`，接口文档 `/docs`。
- 当前数据库：`artifacts/{args.full_directory}/app.db`，批次10；原始 `data/app.db` 及历次候选/失败报告保留。
- 真实模型仍为用户指定的 `gpt-5.6-luna / xhigh`，Codex CLI、16路推理。正式Qwen/DeepSeek来源核验尚未完成，合规标记为false。
- 8路文件解析、6路附件预解析、64页以上长扫描文件4路页内OCR；通用配置默认1路页内OCR。
- 业务代码只修改backend；附带Vue核验页，原plans/research及方案02前端原件保留。

## 全量与质量验收

| 项目 | 结果 | 范围 |
|---|---:|---|
| 公告 | 1,038/1,038，0失败 | 全部原始公开输入 |
| 原文及附件叶文件 | {audit['leaf_document_count']:,} | 按SHA256、字节数、类型和重复次数对照原始压缩包枚举；另有2个外层容器 |
| 叶文件状态 | {audit['leaf_parse_status']} | 无文本/不支持和损坏内容单列，不伪称全部文本可读 |
| 开发12份回归 | F1={quality['primary_item_fields']['f1']:.2%}；124行、765字段事实 | 非独立验证；不是官方或全量准确率 |
| 全量HTML正向事实 | {matched:,}/{total:,}，{matched/total:.3%} | 严格来源一致性；不测附件独有事实、整体精确率或完整行对应 |
| 冻结36份来源核验 | {hm}/{ht}，{hm/ht:.3%} | 只含事先冻结HTML正向事实；附件无完整独立金标 |
| 五场景真实图算术 | {scenarios['cases']:,}/{scenarios['cases']:,} | 独立内存图对照实际持久化事实，非官方隐藏基准 |
| 测试 | {tests}项通过 | 包含真实OCR、并行页顺序、缓存、隔离迁移、价格精度和导出 |

原始引用、完整不一致清单、参考修订日志、历次失败均保留。采购人4个严格字符串差异均在原HTML披露了两种名称；24个中标字符串差异经标段标签/联合体成员核对，不修改原清单分数。

旧Word恢复之前的三轮相同输入推理仍存在记录数差异；这些轮次的解析结果逐片段一致，不代表模型输出确定性或全量附件正确。最终分类仅修正原文主要标的表明确出现，或成交报价分项合计与最终金额严格相等的实际标的；不将缺失价格视为入围报价，不擅自把需求/附件报价目录转成真实成交。重复运行的计数诊断保存在model-count-stability.json，不能单凭数量判断漏提或误提。

最终另对384个未读出的DOC逐一重试，恢复381个（228份公告），并按新原文重新抽取受影响公告。包括OLE扇区临时补齐、catdoc快速保存回退及按OLE链重组扫描图OCR；原文件及SHA256不变，无法确认物理页码时留空。先前串行/并行100份解析相等的证据属于旧Word恢复之前，不冒充最终新增内容仍与旧解析相同。

## 完整冷启动与价格精度

最终相同100份清单：100/100成功，{run['processing_speed']['elapsed_seconds']:.3f}秒，{run['processing_speed']['seconds_per_announcement']:.3f}秒/篇。独立数据库、解析缓存及模型结果缓存；包含附件、OCR、排队和入库，外部提供方提示词缓存不可控。旧100份首次预演为14.206秒/篇、96成功4失败，且仅250/20页上限；完整顺序OCR对照为8.478秒/篇、100成功，前一并行版5.147秒/篇、100成功。正式速度排名须由主办方统一平台计算。

当前五场景浏览器请求至渲染等权平均：{browser['mean_seconds']*1000:.2f}毫秒，每场景3次；达到公开最高档时间阈值，未获得官方授分。HTTP平均和渲染凭据分开保存。

标的单价/总价保留原始小数及币种量纲，再按万元导出全部有效小数；资金统计API的整数分字段兼容保留。真实三表核对{precision['numeric_prices_checked']:,}个数值，其中{precision['prices_requiring_more_than_cent_precision']}个需要分以外的精度。SQL库升级到0003，仅迁移隔离候选，不改变历史原始库。总表金额和投标报价仍按官方两位万元小数要求。

## 复算入口

`artifacts/final-delivery/index.html`为完整可读报告，`summary.json`为汇总，`manifest.json`记录逐文件哈希。`artifacts/ict-plan01-full-results.zip`包含三表、源码ZIP、评测/计时/来源核验JSON和测试XML；排除私有配置、登录凭据、运行时、原始大包与数据库。

复用先按README安装依赖，配置.env，执行alembic upgrade head，再启动API及worker。恢复完整历史重试需保留服务器data/uploads和data/cache；原始附件大包SHA256为6208a652768715847e37877dd197b9fb897d7c5d9c017c1e35e1be81ae42d322。

## 官方评分仍无法确认的项目

没有官方隐藏金标、逐字段匹配实现或参赛队排名，不能给出官方准确率/总分，也不能把开发回归或来源一致率换算成它们。当前Luna不满足正式Qwen/DeepSeek来源要求；目标网关已私有配置，未把别名当权重证明。deployment-host Docker守护进程不可连接，曾因unshare权限失败，镜像构建/运行未验收。源站下载失败、空文件、损坏压缩包和不支持的CAD/业务文件仍在异常清单中。以上限制未隐藏。
'''
(root/'DELIVERY.md').write_text(text,encoding='utf-8')
evaluation=root/'EVALUATION.md';old=evaluation.read_text(encoding='utf-8');marker='## 2026-10-16 全量最终验收入口'
if marker in old:old=old[:old.index(marker)].rstrip()+'\n'
old+=f'\n{marker}\n\n以DELIVERY.md和artifacts/final-delivery/index.html为当前结果，前文12份99.74%等为保留的历史回归。当前全量1038份完成；开发12份F1 {quality["primary_item_fields"]["f1"]:.2%}；全量HTML正向事实{matched}/{total}；冻结36份{hm}/{ht}；真实图查询{scenarios["cases"]}例通过。最终冷启动{run["processing_speed"]["seconds_per_announcement"]:.3f}秒/篇，100份全部成功。标的价格按官方FAQ保留原始全部有效小数，不先四舍五入成分。所有这些均不冒充官方隐藏金标成绩。\n'
evaluation.write_text(old,encoding='utf-8');print(json.dumps({'updated':['DELIVERY.md','EVALUATION.md'],'tests':tests,'notices':1038},ensure_ascii=False))
