"""Bundle reproducible full-input checks, without credentials or runtime data."""
import json,html,hashlib,shutil,subprocess,zipfile,statistics,re,argparse,sqlite3
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime,timezone
from app.evaluation.official import POINTS,render_timing,workbook_format

p=argparse.ArgumentParser();p.add_argument('--benchmark-tag',default='final-legacy-100');p.add_argument('--full-directory',default='full-legacy-all');p.add_argument('--scenarios-directory',default='full-legacy-scenarios');args=p.parse_args()
root=Path(__file__).resolve().parents[1];out=root/'artifacts/final-delivery';out.mkdir(exist_ok=True)
full=root/'artifacts'/args.full_directory;cold=root/'artifacts'/(args.benchmark_tag+'-runtime')/'backend/artifacts'/args.benchmark_tag
def read(path):return json.loads(path.read_text(encoding='utf-8'))
audit=read(full/'engineering-audit.json');quality=read(full/'dev12-quality.json');source=read(full/'source-consistency.json');held=read(full/'heldout36-source-consistency.json')
data_quality=read(full/'quality.json')
scenario_dir=root/'artifacts'/args.scenarios_directory
scenarios=read(scenario_dir/'report.json');benchmark=read(cold/'report.json')
traces=read(root/'artifacts/browser-full-batch/render-traces.json');browser=render_timing(traces)
refinement=read(full/'refinement-report.json');pointers=read(full/'evidence-pointer-repair.json')
precision=read(full/'precision-reconciliation.json');cold_quality=read(cold/'dev12-quality.json')
cold_source=read(root/'artifacts'/(args.benchmark_tag+'-source')/'source-consistency.json')
stability=read(root/'artifacts/full-input-audit/model-count-stability.json')
legacy=read(root/'artifacts/full-legacy-v2-source/refinement-report.json')
before_source=read(root/'artifacts/full-classified-all/source-consistency.json');before_held=read(root/'artifacts/full-classified-all/heldout36-source-consistency.json')
test_suites=ET.parse(root/'artifacts/final-upgrade-tests.xml').getroot().iter('testsuite')
tests={'tests':0,'failures':0,'errors':0,'skipped':0}
for suite in test_suites:
 for key in tests:tests[key]+=int(suite.get(key,'0'))
assert tests['tests']>0 and tests['failures']==0 and tests['errors']==0
fmt=workbook_format((full/'results.xlsx').read_bytes())
assert audit['passed'] and scenarios['all_passed'] and fmt['passed'] and precision['passed']
assert benchmark['job']['processed']==100 and benchmark['job']['failed']==0
assert refinement['statistics'].get('fresh_model_success',0)>=legacy['affected_notice_count']
assert {int(t['batch_id']) for t in traces}=={10}
scan=next(r for r in legacy['records'] if r.get('ocr_pages',0)>0)
with sqlite3.connect('file:'+str(full/'app.db')+'?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row
 scanned=[json.loads(r[0]) for r in db.execute("select bbox_json from document_fragment where document_id=? and text like 'VISUAL_PAGE:%'",(scan['document_id'],))]
 scan_path=Path(scanned[0]['image_path']).resolve();assert root in scan_path.parents and scan_path.is_file()
 scan_items=[dict(r) for r in db.execute('select k.package_key,i.raw_name,i.brand_raw,i.model_raw,i.quantity_raw,i.unit_price_raw,i.amount_raw,i.record_type from line_item i join procurement_package k on k.id=i.package_id join project p on p.id=k.project_id where p.batch_id=10 and p.source_uuid=?',(scan['uuid'],))]
example={'kind':'source recovery illustration, not scored gold','original_doc_sha256':scan['sha256'],'original_filename':scan['filename'],'uuid':scan['uuid'],'embedded_source':scanned[0],'extracted_items':scan_items,'official_score':None}
(out/'legacy-example-records.json').write_text(json.dumps(example,ensure_ascii=False,indent=2),encoding='utf-8')
old=read(root/'artifacts/luna-xhigh-100/report.json')['processing_speed']
serial=read(root/'artifacts/final-cold-100-runtime/backend/artifacts/final-cold-100/report.json')
equivalence=read(root/'artifacts/full-input-audit/cold100-release-parser-equivalence.json');assert equivalence['all_equal']
equivalence={**equivalence,'compared_runs':['final-cold-100','final-classified-100'],'scope':'Historical pure OCR scheduling comparison before legacy DOC source recovery; not a claim that the final new DOC text equals old empty parser results.'}
summary={'created_utc':datetime.now(timezone.utc).isoformat(),'official_score':None,'official_hidden_gold_available':False,
 'actual_model':'gpt-5.6-luna','reasoning_effort':'xhigh','competition_model_compliant':False,'deepseek_equivalence_claimed':False,
 'source_commit':subprocess.check_output(['git','-C',str(root.parent),'rev-parse','HEAD'],text=True).strip(),
 'tests':tests,
 'full_source_revalidation_commit':refinement['source_code_commit'],'full_input_engineering':{k:v for k,v in audit.items() if k not in {'source_documents_needing_review','review_issue_counts','bad_item_evidence','bad_award_suppliers'}},
 'development12':{k:quality[k] for k in ['completed','failed','expected_actual_items','matched_actual_rows','missing_actual_rows','extra_actual_rows','primary_item_fields','error_field_count']},
 'html_positive_consistency':{k:v for k,v in source.items() if k not in {'errors','purchaser_errors','winner_errors'}},
 'heldout36_html_positive_consistency':{k:v for k,v in held.items() if k not in {'errors','purchaser_errors','winner_errors'}},
 'real_graph_scenarios':scenarios,'browser_request_to_render':browser,'cold100':benchmark['processing_speed'],
 'previous100':old,'serial_fullcoverage100':serial['processing_speed'],'parser_equivalence':equivalence,'cold_speedup_ratio':old['seconds_per_announcement']/benchmark['processing_speed']['seconds_per_announcement'],
 'full_xlsx_format':fmt,'evidence_pointer_repair':pointers['statistics'],'docker_verified':False,
 'source_price_to_export_fidelity':precision,'cold100_development12':cold_quality,'cold100_html_positive_consistency':{k:v for k,v in cold_source.items() if k not in {'errors','purchaser_errors','winner_errors'}},
 'persisted_record_field_nulls':{'all_record_types_count':data_quality['line_items'],'missing':data_quality['field_missing'],'extraction_omissions_inferred':False},
 'repeated_model_row_count_stability':stability,
 'legacy_source_recovery':{k:v for k,v in legacy.items() if k!='records'},
 'source_consistency_change_after_legacy_recovery':{'full_before_matched':sum(v['matched'] for v in before_source['per_field'].values()),'full_after_matched':sum(v['matched'] for v in source['per_field'].values()),'frozen36_before_matched':sum(v['matched'] for v in before_held['per_field'].values()),'frozen36_after_matched':sum(v['matched'] for v in held['per_field'].values()),'references_modified':False,'older_outputs_selected_for_higher_score':False},
 'limitations':['No official hidden gold, matching implementation or rank: no official total can be computed.',
 'The 12-notice score is a development regression, not independent full-data accuracy.',
 'The full/36-notice HTML checks measure positive disclosed facts only; no complete attachment gold or overall precision.',
 'Repeated inference can change row counts even when every parser fragment is identical; count differences alone do not establish correctness.',
 'Unparseable original downloads, empty files, unsupported CAD/business formats and invalid archives remain visible.',
 'Luna is the user-requested development model. Formal Qwen/DeepSeek provenance and deployment still require verification.',
 'Docker daemon unavailable on deployment-host; native Python and Vue service verified instead.']}
(out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
files={
 'results.xlsx':full/'results.xlsx','engineering-audit.json':full/'engineering-audit.json','refinement-report.json':full/'refinement-report.json',
 'api-verification.json':full/'api-verification.json','openapi.json':root/'artifacts/openapi.json',
 'evidence-pointer-repair.json':full/'evidence-pointer-repair.json','dev12-quality.json':full/'dev12-quality.json','dev12-predictions.json':full/'dev12-predictions.json',
 'source-consistency.json':full/'source-consistency.json','heldout36-source-consistency.json':full/'heldout36-source-consistency.json',
 'scenarios-report.json':scenario_dir/'report.json','scenarios-expected.json':scenario_dir/'expected-cases.json','scenarios-actual.json':scenario_dir/'actual-cases.json',
 'browser-render-traces.json':root/'artifacts/browser-full-batch/render-traces.json','cold100-report.json':cold/'report.json','cold100-results.xlsx':cold/'results.xlsx','cold100-input-manifest.json':cold/'input-manifest.json',
 'cold100-source-metadata.json':root/'artifacts'/(args.benchmark_tag+'-runtime')/'run-state.json','first-full-pass-report.json':root/'artifacts/full-v6-all/report.json',
 'tested-backend-source.zip':root/'artifacts'/(args.benchmark_tag+'-runtime')/'source.zip',
 'serial100-report.json':root/'artifacts/final-cold-100-runtime/backend/artifacts/final-cold-100/report.json','parser-equivalence.json':root/'artifacts/full-input-audit/cold100-release-parser-equivalence.json','source-difference-notes.json':full/'source-difference-notes.json',
 'full-input-archive-audit.json':root/'artifacts/full-input-audit/archive-release-audit.json','html-reference-v1.json':root/'artifacts/full-html-source-check/reference.json','html-reference-v2.json':root/'artifacts/full-html-source-check/reference-v2.json',
 'dev12-reference-v1.1.json':root/'artifacts/quality-eval-v1/reference-v1.1.json','tests.xml':root/'artifacts/final-upgrade-tests.xml',
 'precision-reconciliation.json':full/'precision-reconciliation.json','cold100-dev12-quality.json':cold/'dev12-quality.json','cold100-dev12-predictions.json':cold/'dev12-predictions.json',
 'batch-quality-with-historical-diagnostics.json':full/'quality.json',
 'legacy-source-recovery.json':root/'artifacts/full-legacy-v2-source/refinement-report.json','legacy-source-fresh-manifest.json':root/'artifacts/full-legacy-v2-source/fresh-manifest.json','remaining-source-probe.json':root/'artifacts/remaining-source-probe.json',
 'legacy-embedded-scan.png':scan_path,
 'cold100-source-consistency.json':root/'artifacts'/(args.benchmark_tag+'-source')/'source-consistency.json','model-count-stability.json':root/'artifacts/full-input-audit/model-count-stability.json',
 'html-reference-v1.sha256':root/'artifacts/full-html-source-check/reference.sha256','html-reference-v2.sha256':root/'artifacts/full-html-source-check/reference-v2.sha256',
 'dev12-reference-v1.1.sha256':root/'artifacts/quality-eval-v1/reference-v1.1.sha256','DELIVERY.md':root/'DELIVERY.md','EVALUATION.md':root/'EVALUATION.md'}
for name,path in files.items():shutil.copy2(path,out/name)
(out/'parser-equivalence.json').write_text(json.dumps(equivalence,ensure_ascii=False,indent=2),encoding='utf-8')
source_zip=out/'backend-source.zip';subprocess.run(['git','-C',str(root.parent),'archive','--format=zip','--output',str(source_zip),'HEAD','backend'],check=True)
with zipfile.ZipFile(source_zip) as z:
 assert all(not any(part in {'.private','data','artifacts','node_modules','.runtime','.tools'} for part in Path(n).parts) and Path(n).name!='.env' for n in z.namelist())
 assert all(not re.search(rb'\bsk-[A-Za-z0-9_-]{32,}\b|-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----',z.read(n)) for n in z.namelist() if not n.endswith('/'))
e=lambda v:html.escape(str(v));pct=lambda x:f'{100*x:.3f}%'
def table(headers,rows):return '<table><thead><tr>'+''.join('<th>'+e(h)+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+e(v)+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table>'
fields={'name':'名称','category':'品目','brand':'品牌','model':'规格型号','quantity':'数量','unit_price_fen':'单价','total_price_fen':'总价'}
point_names={'coverage':'文件格式覆盖','field_capability':'七字段提取能力','extraction_accuracy':'提取准确性','processing_speed':'处理速度','scenarios':'五个业务场景','platform':'平台功能','stack':'技术栈','query_efficiency':'查询与渲染速度','materials_demo':'材料和演示'}
check_names={'all_input_notices_checkpointed':'公告处理记录与原始输入完全对应','all_input_notices_have_project':'每份公告均已建立项目记录','all_checkpoints_completed':'全部公告处理成功','all_item_evidence_in_same_notice':'所有标的证据均属于同一公告','all_award_suppliers_in_same_batch':'中标供应商均属于同一数据批次','database_quick_check':'数据库完整性检查','all_input_leaf_documents_registered':'原文与附件内容哈希、字节数、类型及重复次数均一致'}
facts=sum(r['expected'] for r in source['per_field'].values());matched=sum(r['matched'] for r in source['per_field'].values())
cards=[('全量公告',f"{audit['checkpoint_status'].get('completed',0)} / 1,038"),('原文/附件叶文件',audit['leaf_document_count']),('12份回归 F1',pct(quality['primary_item_fields']['f1'])),('冷启动100份 秒/篇',f"{benchmark['processing_speed']['seconds_per_announcement']:.3f}")]
body=''.join('<div class="card"><small>'+e(k)+'</small><strong>'+e(v)+'</strong></div>' for k,v in cards)
body='<div class="cards">'+body+'</div>'
body+='<h2>已完成的全量验收</h2>'+table(['检查','结果'],[(check_names[k],'通过' if v else '未通过') for k,v in audit['checks'].items()])
body+='<p>测试记录：'+e(tests)+'。长扫描PDF启用4路逐页OCR。旧Word恢复之前的串行/并行100份对照，全部解析片段和警告相同：'+e(equivalence['all_equal'])+'，共'+e(equivalence['fragments_compared'])+'个片段，只忽略运行时间和图像缓存根目录。最终版新增旧Word正文和扫描图恢复，因此不声称与旧版所有解析输出相同。模型响应仍会变化；历史各轮有'+e(stability['notices_with_different_actual_row_counts'])+'份实际标的计数不同，此诊断完整保留，不能据此认定哪轮正确。</p>'
body+='<p>对原先384个未读出的DOC逐一重试，恢复'+e(legacy['statistics']['documents_recovered'])+'个，剩余'+e(legacy['statistics'].get('still_unreadable',0))+'个；涉及'+e(legacy['affected_notice_count'])+'份公告，已按新读出的原文重新抽取。恢复包括临时补齐OLE存储扇区、快速保存格式回退，以及按OLE链重组原始扫描图后OCR。原压缩包、DOC字节和内容哈希均保留；无法确认物理页码的内嵌图不编造页码。</p>'
body+='<details><summary>示例：此前读不出的DOC内嵌原始扫描图</summary><p>'+e(scan['filename'])+'。原图来自Word存储流；物理页码保持未知。声明中的从业人数、营业收入、资产总额应与采购数量和成交价格区分。<a href="legacy-example-records.json">查看同一公告实际提取记录</a>（示例说明，不作为独立金标评分）。</p><img src="legacy-embedded-scan.png" alt="从原始旧Word存储流恢复的中小企业声明扫描图" style="display:block;max-width:100%;height:auto;margin:20px auto"></details>'
body+='<p>所有输入均按内容SHA256、字节数、文件类型和重复次数核验登记，并完成公告抽取。文件登记不等于文件内容全部可解析；损坏、下载失败、空文件和无可提取文本的内容单独记录。叶文件处理状态：'+e(audit['leaf_parse_status'])+'；另有2个外层输入包容器，不计为待解析文档。</p>'
body+='<h2>数据质量与字段空缺</h2><p>难点包括扫描表、旧DOC、嵌入式图片、伪扩展名、跨页报价、金额单位、分包映射及框架/需求边界。以下为全部'+e(data_quality['line_items'])+'条保存记录（包括单价、框架、需求等）的字段空值计数；原文未披露与算法漏提尚不能仅据空值区分。</p>'
null_labels={'raw_name':'名称','category':'品目','brand_raw':'品牌','model_raw':'规格型号','quantity_raw':'原始数量','unit_price_fen':'可计算单价','total_price_fen':'可计算总价'}
body+=table(['字段','保存记录中空值数','比例'],[(null_labels[k],v,pct(v/data_quality['line_items'])) for k,v in data_quality['field_missing'].items()])
body+='<h2>原文质量核对</h2><p>12份参考包含124行、765个非空字段事实，属于反复修复的开发集。全量 HTML 清单只核对预先冻结的正向事实，允许同名记录中的事实存在性匹配；不测未披露空值、附件独有事实、整行对应或总体精确率，不能称为全量准确率。</p>'
body+=table(['字段','全量匹配/应有事实','严格一致率'],[(fields[k],f"{v['matched']} / {v['expected']}",pct(v['consistency'])) for k,v in source['per_field'].items()])
body+='<p>合计 '+e(matched)+' / '+e(facts)+'。采购人 '+e(source['purchasers'])+'；已公布中标关系 '+e(source['winner_positive_relations'])+'。不一致清单完整保留，其中含摘要/明细拆分、规格原文与型号语义、单价/总价口径差异，不能全部解释成提取错误。</p>'
body+='<p>独立冻结的36份只读验收：'+e(sum(v['matched'] for v in held['per_field'].values()))+' / '+e(sum(v['expected'] for v in held['per_field'].values()))+' 个 HTML 正向事实匹配；附件尚无完整独立人工标注。</p>'
body+='<p>补读旧Word后，全量HTML严格匹配由'+e(sum(v['matched'] for v in before_source['per_field'].values()))+'变为'+e(matched)+'，36份只读核验由'+e(sum(v['matched'] for v in before_held['per_field'].values()))+'变为'+e(sum(v['matched'] for v in held['per_field'].values()))+'。新增原文和重新推理使部分表述发生变化；未把这些差异一律判为正确，也未回填参考答案或为更高成绩挑选旧输出。当前仍存在未匹配字段。</p>'
body+='<p>最新100份重新推理中的12份开发回归F1：'+pct(cold_quality['primary_item_fields']['f1'])+'；100份HTML正向事实 '+e(sum(v['matched'] for v in cold_source['per_field'].values()))+' / '+e(sum(v['expected'] for v in cold_source['per_field'].values()))+'。该数值不等于全量附件准确率。真实XLSX按独立Decimal解析核对'+e(precision['numeric_prices_checked'])+'个价格，'+e(precision['prices_requiring_more_than_cent_precision'])+'个需要高于分的精度，全部保持原值；标的万元金额保留全部有效小数。</p>'
body+='<h2>五类查询和速度</h2>'+table(['场景','真实数据独立图计算用例','通过'],[(k,v['cases'],v['passed']) for k,v in scenarios['scenarios'].items()])
body+='<p>查询算术由独立内存图计算核对，证明持久化数据上的查询逻辑；不替代上游提取质量或官方隐藏场景答案。</p>'
body+=table(['指标','结果'],[('固定100份原基线 秒/篇',old['seconds_per_announcement']),('本轮冷应用缓存 秒/篇',benchmark['processing_speed']['seconds_per_announcement']),('相对提速倍数',round(summary['cold_speedup_ratio'],2)),('五场景浏览器请求至渲染平均 秒',round(browser['mean_seconds'],4))])
body+='<p>冷启动测试使用独立数据库/解析缓存/模型结果缓存，固定与旧预演相同100份输入、Luna xhigh，16路模型、8+6路文件解析、长扫描文件4路页内OCR。初始14.206秒/篇的旧预演仅96份成功，页上限250/OCR20；本轮及串行完整对照均为1,000/1,000页上限。串行完整对照为'+e(serial['processing_speed']['seconds_per_announcement'])+'秒/篇，'+e(serial['job']['failed'])+'份失败。服务端提示词缓存不在团队控制范围。均为团队服务器计时，不能代替官方统一平台速度排名。</p>'
body+='<h2>官方评分对应与尚未验收部分</h2>'+table(['分项','校内赛上限','决赛小组赛上限','本轮证据/限制'],[(point_names[k],POINTS['school_reference'][k],POINTS['final_group'][k], {'coverage':'全量文件登记与解析问题清单','field_capability':'7字段回归及全量正向原文检查','extraction_accuracy':'隐藏金标/匹配算法/参赛队排名不可见，正式分数未知','processing_speed':'固定100份真实冷启动；正式排名未知','scenarios':'全量真实图查询核对；无官方隐藏答案','platform':'原生服务、Vue核验页、上传/证据/导出已验收；Docker不可连接','stack':'Python + Vue 3','query_efficiency':'五场景浏览器真实渲染计时；正式环境需复验','materials_demo':'源码、三表、测试记录、参考哈希与复算工具已打包'}[k]) for k in POINTS['school_reference']])
body+='<p class="notice">官方总分未知。当前实际模型为 GPT-5.6 Luna / xhigh，按用户要求用于开发，不能证明 DeepSeek 效果，也不满足正式 Qwen/DeepSeek 来源核验。Docker 当前不可连接，镜像运行未宣称通过。</p>'
body+='<h2>下载与复核</h2><ul>'+''.join('<li><a href="'+e(n)+'">'+e(n)+'</a></li>' for n in ['results.xlsx','backend-source.zip','summary.json','engineering-audit.json','dev12-quality.json','source-consistency.json','heldout36-source-consistency.json','cold100-report.json','browser-render-traces.json','scenarios-report.json'])+'</ul>'
body+='<details><summary>全量未匹配事实与源文件问题</summary><pre>'+e(json.dumps({'fields':source['errors'],'purchasers':source['purchaser_errors'],'winners':source['winner_errors'],'files':audit['source_documents_needing_review']},ensure_ascii=False,indent=2))+'</pre></details>'
page='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>赛题五 · 全量开发验收报告</title><style>body{font:16px/1.65 system-ui,sans-serif;background:#f2f5fa;color:#18263e;max-width:1180px;margin:40px auto;padding:0 24px}h1{font-size:32px}h2{margin-top:38px}table{border-collapse:collapse;width:100%;background:white}th,td{text-align:left;border:1px solid #d9e1ec;padding:10px 14px}th{background:#e6eef9}.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:18px}.card{background:#fff;padding:24px;border-radius:12px}strong{display:block;font-size:26px}small{color:#5d6d87}.notice{padding:20px;background:#fff2db;border-radius:12px}pre{white-space:pre-wrap;word-break:break-all;background:white;padding:20px}a{color:#1457b8}@media(max-width:700px){.cards{grid-template-columns:1fr 1fr}}</style><h1>赛题五 · 全量开发验收报告</h1><p>'+e(summary['created_utc'])+' · deployment-host · 官方总分未评</p>'+body+'</html>'
(out/'index.html').write_text(page,encoding='utf-8')
manifest={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in out.iterdir() if f.is_file() and f.name!='manifest.json'}
(out/'manifest.json').write_text(json.dumps(manifest,indent=2))
bundle=out.parent/'ict-plan01-full-results.zip'
with zipfile.ZipFile(bundle,'w',zipfile.ZIP_DEFLATED) as z:
 for f in out.iterdir():
  if f.is_file():z.write(f,f.name)
print(json.dumps({'report':str(out/'index.html'),'bundle':str(bundle),'summary':str(out/'summary.json'),'bytes':bundle.stat().st_size},ensure_ascii=False))
