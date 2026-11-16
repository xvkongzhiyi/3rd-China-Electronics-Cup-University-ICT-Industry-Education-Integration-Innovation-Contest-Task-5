import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {Workbook,SpreadsheetFile,FileBlob} from '@oai/artifact-tool';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../artifacts/quality-eval-v1');
const out=path.join(root,'outputs','quality-v1');await fs.mkdir(out,{recursive:true});
if(process.argv.includes('--preview-scope')){
 const saved=await SpreadsheetFile.importXlsx(await FileBlob.load(path.join(out,'quality-evaluation.xlsx')));
 const b=await saved.render({sheetName:'漏提与错例',range:'A562:G564',scale:1,format:'png'});
 await fs.writeFile(path.join(out,'scope-errors.png'),new Uint8Array(await b.arrayBuffer()));
 process.exit(0);
}
const q=JSON.parse(await fs.readFile(path.join(root,'quality-report.json'),'utf8'));
const ref=JSON.parse(await fs.readFile(path.join(root,'reference-v1.json'),'utf8'));
const labels={name:'名称',category:'品目',brand:'品牌',model:'型号',quantity:'数量（数值）',unit_price_fen:'单价',total_price_fen:'总价'};
const wb=Workbook.create();const s=wb.worksheets.add('成绩');const r=wb.worksheets.add('参考明细');const e=wb.worksheets.add('漏提与错例');
const blue='#263C59',red='#B42318',light='#FEF0ED',muted='#566577';
function base(sh,last){sh.showGridLines=false;sh.getRange(`A1:${last}`).format.font={name:'Arial',size:10,color:'#1F2937'};sh.getRange(`A1:${last}`).format.verticalAlignment='center';sh.getRange(`A1:${last}`).format.rowHeight=23;}
function header(sh,range){sh.getRange(range).format={fill:blue,font:{name:'Arial',size:10,bold:true,color:'#FFFFFF'},horizontalAlignment:'center',verticalAlignment:'center',rowHeight:28};}
base(s,'H48');s.tabColor=blue;s.getRange('A1:A48').format.columnWidthPx=290;s.getRange('B1:H48').format.columnWidthPx=112;
s.getRange('A2').values=[['Luna xhigh 质量自测']];s.getRange('A2').format.font={size:16,bold:true};
s.getRange('A3').values=[['12 篇固定样本，原始成交资料核对；参考答案由助手整理，非官方答案。']];s.getRange('A3').format.font.color=muted;
s.getRange('A5').values=[['主要结论：漏提严重，当前不能认定效果够好。']];s.getRange('A5').format.font={bold:true,color:red};
s.getRange('A7:H7').values=[['明细字段','正确 TP','错误 FP','漏提 FN','精确率','召回率','F1','参考事实数']];header(s,'A7:H7');
const fields=Object.entries(q.per_field);
s.getRange('A8:H14').values=fields.map(([f,v])=>[labels[f],v.tp,v.fp,v.fn,null,null,null,null]);
for(let row=8;row<=14;row++)s.getRange(`E${row}:H${row}`).formulas=[[`=B${row}/(B${row}+C${row})`,`=B${row}/(B${row}+D${row})`,`=2*B${row}/(2*B${row}+C${row}+D${row})`,`=SUM(B${row},D${row})`]];
s.getRange('A15').values=[['全部 7 个字段（微平均）']];s.getRange('B15:D15').formulas=[['=SUM(B8:B14)','=SUM(C8:C14)','=SUM(D8:D14)']];
s.getRange('E15:H15').formulas=[['=B15/(B15+C15)','=B15/(B15+D15)','=2*B15/(2*B15+C15+D15)','=SUM(B15,D15)']];
s.getRange('A15:H15').format.fill='#EDF2F7';s.getRange('A15:H15').format.font.bold=true;s.getRange('E8:G15').setNumberFormat('0.00%');s.getRange('B8:D15').setNumberFormat('0');s.getRange('H8:H15').setNumberFormat('0');
s.getRange('A17').values=[['124 条明确成交明细，提取 38 条，漏 86 条；其中 81 条来自两篇整篇失败公告。']];
s.getRange('A18').values=[[`仅看成功且口径明确的 7 篇：字段召回 ${(q.conditional_on_completed_notices.recall*100).toFixed(2)}%，F1 ${(q.conditional_on_completed_notices.f1*100).toFixed(2)}%。`]];
s.getRange('A19').values=[['100% 精确率只适用于上方明确成交范围；折扣/单价的 3 条误分类记录在下方单列。']];s.getRange('A19').format.font.color=red;
s.getRange('A21:H21').values=[['关系与金额','正确 TP','错误 FP','漏提 FN','精确率','召回率','F1','参考事实数']];header(s,'A21:H21');
const relations=[['采购人',q.purchaser_relations],['包号与中标供应商',q.award_supplier_relations],['明确成交包金额',q.award_amount_facts],['包号与投标主体',q.package_bidder_relations]];
s.getRange('A22:H25').values=relations.map(([name,v])=>[name,v.tp,v.fp,v.fn,null,null,null,null]);
for(let row=22;row<=25;row++)s.getRange(`E${row}:H${row}`).formulas=[[`=B${row}/(B${row}+C${row})`,`=B${row}/(B${row}+D${row})`,`=2*B${row}/(2*B${row}+C${row}+D${row})`,`=SUM(B${row},D${row})`]];
s.getRange('E22:G25').setNumberFormat('0.00%');
s.getRange('A28:H28').values=[['公告编号','运行结果','参考明细数','输出实际明细','正确字段','漏提字段','字段召回','字段 F1']];header(s,'A28:H28');
s.getRange('A29:H40').values=q.per_notice.map(x=>[x.uuid,x.status==='completed'?'完成':'整篇失败',x.fields?x.expected_actual_items:'口径另列',x.predicted_actual_items,x.fields?.tp??null,x.fields?.fn??null,x.fields?.recall??null,x.fields?.f1??null]);
s.getRange('G29:H40').setNumberFormat('0.00%');s.getRange('B29:B40').conditionalFormats.add('containsText',{text:'失败',format:{fill:light,font:{bold:true,color:red}}});
const notes=[
 '2 篇失败公告含 81 条明细，贡献 514 / 553 个漏提字段；成功公告仍漏 5 行、4 个价格字段。',
 '湛江运维：95% 折扣前基数 366 万元被写成实际成交明细金额；包成交总额为空。',
 '彩票终端：两条单价记录被写成实际成交；13,000 元单价又被写成包成交金额。',
 '朝阳项目 3 个商品名称原文空缺，不推断名称；采购人、包号、供应商、金额仍评分。',
 '窗帘分项最终价格未明确，不参与价格评分；HTML 取整数量和附件精确数量均接受。',
 '数量主指标只比较数值；另有 4 个匹配行缺少单位，见错例。',
 '本样本抽中原 100 篇中的 2 / 4 篇失败公告；43.40% 不能外推为全量或官方分数。',
];for(let i=0;i<notes.length;i++)s.getRange(`A${42+i}`).values=[[notes[i]]];

base(r,`N${ref.items.length+4}`);r.getRange('A1:A130').format.columnWidthPx=185;r.getRange('B1:B130').format.columnWidthPx=42;r.getRange('C1:C130').format.columnWidthPx=265;r.getRange('D1:F130').format.columnWidthPx=165;r.getRange('G1:G130').format.columnWidthPx=75;r.getRange('H1:H130').format.columnWidthPx=65;r.getRange('I1:J130').format.columnWidthPx=100;r.getRange('K1:K130').format.columnWidthPx=20;r.getRange('L1:N130').format.columnWidthPx=300;
r.getRange('A1').values=[['参考成交明细（124 条）']];r.getRange('A1').format.font={size:14,bold:true};r.getRange('A2').values=[['金额单位：元。空白表示原文未知；未评分字段和数量冲突见最后一列。']];
r.getRange('A4:N4').values=[['公告编号','包','名称','品目','品牌','型号','数量','单位','单价（元）','总价（元）','','HTML 原文位置','附件位置','范围说明']];header(r,'A4:J4');header(r,'L4:N4');
r.getRange(`A5:N${ref.items.length+4}`).values=ref.items.map(x=>[x.uuid,x.package,x.name,x.category,x.brand,x.model,x.quantity===null?null:Number(x.quantity),x.unit,x.unit_price_fen===null?null:x.unit_price_fen/100,x.total_price_fen===null?null:x.total_price_fen/100,null,x.source,x.attachment_source??'',x.excluded_fields.length?'分项最终价格未明，不评分；数量可接受 '+x.quantity_alternatives.join(' / '):x.note??'']);
r.getRange('C5:F128').format.wrapText=true;r.getRange('L5:N128').format.wrapText=true;r.getRange('A5:N128').format.rowHeight=65;r.getRange('I5:J128').setNumberFormat('#,##0.00');r.getRange('G5:G128').setNumberFormat('0.####');r.freezePanes.freezeRows(4);r.freezePanes.freezeColumns(2);

const errorRows=q.errors.map(x=>[x.uuid,x.package,x.name,labels[x.field],x.expected,x.predicted,x.reason,null,x.source+(x.attachment_source?'；'+x.attachment_source:'')]);
for(const x of q.missing_units_on_matched_rows)errorRows.push([x.uuid,'',x.name,'数量单位',x.expected,x.predicted,'匹配行单位漏填（主指标外）',null,x.source]);
for(const x of q.special_cases)errorRows.push([x.uuid,'','整篇计价口径','成交范围',x.uuid==='t20260509_26538074'?'商品名称为空，不推断名称':x.uuid==='t20260804_27068150'?'95% 折扣；366 万元是计价基数':'执行单价；无实际采购总量',x.predicted_actual_items.map(i=>`${i.raw_name} / 总价${i.total_price_fen===null?'空':i.total_price_fen/100}`).join('；')||'未输出命名明细',x.finding,null,x.source]);
base(e,`I${errorRows.length+4}`);e.getRange('A1:A565').format.columnWidthPx=185;e.getRange('B1:B565').format.columnWidthPx=40;e.getRange('C1:C565').format.columnWidthPx=260;e.getRange('D1:D565').format.columnWidthPx=100;e.getRange('E1:F565').format.columnWidthPx=190;e.getRange('G1:G565').format.columnWidthPx=240;e.getRange('H1:H565').format.columnWidthPx=20;e.getRange('I1:I565').format.columnWidthPx=340;
e.getRange('A1').values=[['漏提字段与计价错例']];e.getRange('A1').format.font={size:14,bold:true};e.getRange('A2').values=[['价格字段以分记录，便于逐字段复算；另列单位漏填和 3 个特殊口径。']];e.getRange('A4:I4').values=[['公告编号','包','明细名称','字段','参考值','模型输出','原因 / 判断','','原文依据']];header(e,'A4:G4');header(e,'I4');
e.getRange(`A5:I${errorRows.length+4}`).values=errorRows;e.getRange(`C5:G${errorRows.length+4}`).format.wrapText=true;e.getRange(`I5:I${errorRows.length+4}`).format.wrapText=true;e.getRange(`A5:I${errorRows.length+4}`).format.rowHeight=65;e.freezePanes.freezeRows(4);e.freezePanes.freezeColumns(2);
e.getRange(`A${errorRows.length+2}:I${errorRows.length+4}`).format.rowHeight=110;
// Verify a representative input edit propagates through the same summary formulas, then restore.
const old=s.getRange('B8').values[0][0];s.getRange('B8').values=[[old+1]];if(s.getRange('B15').values[0][0]!==q.primary_item_fields.tp+1)throw new Error('Summary did not recalculate');s.getRange('B8').values=[[old]];
wb.recalculate();
const summary=await wb.inspect({kind:'table',range:'成绩!A15:H15',include:'values,formulas',tableMaxRows:1,tableMaxCols:8,maxChars:2000});console.log(summary.ndjson);
const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:20},maxChars:2000});console.log(errors.ndjson);
for(const [sheetName,range,name] of [['成绩','A1:H25','score'],['成绩','A28:H48','sample'],['参考明细','A1:J9','reference'],['漏提与错例','A1:G9','errors']]){
 const b=await wb.render({sheetName,range,scale:1,format:'png'});await fs.writeFile(path.join(out,`${name}.png`),new Uint8Array(await b.arrayBuffer()));
}
const xlsx=await SpreadsheetFile.exportXlsx(wb);await xlsx.save(path.join(out,'quality-evaluation.xlsx'));

const esc=x=>String(x??'空').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));const pct=x=>x===null?'—':(x*100).toFixed(2)+'%';
const table=(headers,rows)=>`<div class="scroll"><table><thead><tr>${headers.map(x=>`<th>${esc(x)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(x=>`<td>${esc(x)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
const html=`<!doctype html><html lang="zh-CN"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Luna xhigh 质量自测结果</title><style>body{font:16px/1.7 "Microsoft YaHei",sans-serif;color:#24344a;max-width:1180px;margin:40px auto;padding:0 24px;background:#f7f9fc}h1{font-size:30px}h2{font-size:21px;margin-top:36px}.lead{background:#fff1ed;border-left:5px solid #bb3d24;padding:18px 22px}.muted{color:#68798d}.scroll{overflow:auto}table{border-collapse:collapse;background:white;width:100%;font-size:14px}th,td{padding:10px 12px;border-bottom:1px solid #e3e8ee;text-align:left;vertical-align:top}th{background:#263c59;color:white;white-space:nowrap}code{font-size:13px}details{background:white;padding:16px;margin-top:20px}li{margin:8px 0}a{color:#235bbc}</style><h1>Luna xhigh 质量自测结果</h1><p class="muted">实际模型 gpt-5.6-luna，思考强度 xhigh。使用已保存的首轮批次 4 输出；没有重新生成本批预测，没有调用 DeepSeek。</p><div class="lead"><strong>本轮已经完成。主要问题是漏提，当前效果还不足以认定为“够好”。</strong><br>124 条明确成交明细只提取 38 条；字段召回 <strong>${pct(q.primary_item_fields.recall)}</strong>，F1 <strong>${pct(q.primary_item_fields.f1)}</strong>。2 篇整篇失败导致 81 行缺失；成功公告仍漏了 5 行。另有 3 条折扣/单价记录被标成实际成交明细，单独列为计价口径错误。</div><h2>如何读这个分数</h2><p>从原 100 篇中按固定随机种子抽取 12 篇，先逐项核对原公告和成交报价附件，冻结参考答案，再读取模型输出。参考答案由助手依据原始资料整理，尚未经独立人工复核，属于项目自测，<strong>不是官方分数</strong>。抽中的 2 篇失败公告包含大量条目，12 篇中失败率高于全 100 篇的 4%；这份小样本分数不能直接推算全量成绩。</p><p>9 篇具有明确实际成交清单，共 124 行、765 个非空可评分字段事实。其余 3 篇的商品名称空缺、折扣率或单价口径，保留采购人、包号和供应商评价，成交明细另列检查。未披露字段的正确空值不会提高分数。数量主指标比较数值，单位另列；窗帘未披露最终分项价，故不打价格分，HTML 取整数量和附件精确数量均接受。</p><h2>逐字段结果</h2>${table(['字段','正确 TP','错误 FP','漏提 FN','精确率','召回率','F1'],fields.map(([f,v])=>[labels[f],v.tp,v.fp,v.fn,pct(v.precision),pct(v.recall),pct(v.f1)]).concat([['微平均',q.primary_item_fields.tp,q.primary_item_fields.fp,q.primary_item_fields.fn,pct(q.primary_item_fields.precision),pct(q.primary_item_fields.recall),pct(q.primary_item_fields.f1)]]))}<p><strong>100% 精确率仅针对上表明确成交清单范围内已输出字段。</strong>它不覆盖下方单列的计价误分类，也不代表整体准确率。仅看成功且成交口径明确的 7 篇，仍只有 ${pct(q.conditional_on_completed_notices.recall)} 字段召回、${pct(q.conditional_on_completed_notices.f1)} F1。</p><h2>采购关系与金额</h2>${table(['事实类型','正确','错误','漏提','召回率','F1'],relations.map(([n,v])=>[n,v.tp,v.fp,v.fn,pct(v.recall),pct(v.f1)]))}<p>投标参与关系仅评估公开披露的名单；北京公告未公开完整名单，未将未公开名单当成负例。单价和折扣项目不纳入“明确成交包金额”评分。</p><h2>12 篇样本逐篇结果</h2>${table(['公告编号','项目','状态','明确成交参考行','输出实际明细行','字段召回','字段 F1'],q.per_notice.map(x=>[x.uuid,x.name,x.status==='completed'?'完成':'整篇失败',x.fields?x.expected_actual_items:'计价/名称另列',x.predicted_actual_items,pct(x.fields?.recall??null),pct(x.fields?.f1??null)]))}<h2>具体问题与处理优先级</h2><ol><li><strong>两篇复杂公告整篇校验失败。</strong>揭阳设备项目漏 63 行、424 个字段；佛山地质服务项目漏 18 行、90 个字段。合计 514 个漏提字段，占本次 553 个漏提字段的 92.95%。这是当前最需要修复的原因，不能把失败公告排除后报高分。</li><li><strong>成功公告也会整行漏提。</strong>济南工程职业技术学院多媒体教室项目，原文 7 行只输出 2 行，漏掉中控主机、触摸屏控制终端、控制管理软件、教学演示输入终端、布线维护安装服务，共 35 个字段。</li><li><strong>折扣前基数被当实际成交。</strong>湛江设备运维公告成交为 95% 折扣率，模型虽然没有填写包成交总额，却把附件中的 366 万元计价基数写进 actual_award 明细总价。</li><li><strong>单价合同被当成完整实际成交。</strong>彩票终端两包各 13,000 元的中标单价被写成包成交金额；12,960 / 12,985 元执行单价被写成模拟数量 1 的实际明细总价，原文没有披露实际采购总量。</li><li><strong>价格和单位漏填。</strong>青岛两项设备“明细报价”258,000 / 240,000 元未进入明细单价、总价，共 4 个字段；另外 4 个已匹配条目漏数量单位，未混入上表主指标。</li></ol><h2>特殊原文口径</h2>${table(['公告','原文情况','本次评价'],q.special_cases.map(x=>[x.uuid,x.reason,x.finding]))}<h2>评分规则与复算</h2><p>按公告、包号、名称精确匹配行；同名条目一一匹配，保留标点和原文表述，只统一 Unicode 和排版空白。数字用 Decimal 比较，价格按分四舍五入后精确比较。不接受语义模糊匹配；错误值同时计一次 FP 和 FN，整篇失败全部计漏提。P=TP/(TP+FP)，R=TP/(TP+FN)，F1=2TP/(2TP+FP+FN)。</p><p>参考冻结时间：${esc(ref.frozen_utc)}；预测读取时间：${esc(JSON.parse(await fs.readFile(path.join(root,'predictions-v1.json'),'utf8')).captured_utc)}。参考文件 SHA256：<code>${esc(q.reference_sha256)}</code>。</p><p><a href="outputs/quality-v1/quality-evaluation.xlsx">完整评测表</a> · <a href="reference-v1.json">冻结参考答案及来源清单</a> · <a href="predictions-v1.json">原始预测快照</a> · <a href="quality-report.json">机器可读分数与全部错例</a></p><p>这轮评价覆盖成交明细、采购人、供应商、包号、金额和公开投标关系。五类分析场景的独立答案质量、全量隐藏数据与官方排名分仍未完成；这份报告不对这些项目报分。既有 100 篇的 96% 是运行成功率，不能当作提取准确率。此报告记录修复前的实测问题，不宣称这些问题已经修复。</p><details><summary>展开全部 553 个漏提字段（另有单位与计价错例见完整表）</summary>${table(['公告','明细','字段','参考值','输出','原因'],q.errors.map(x=>[x.uuid,x.name,labels[x.field],x.expected,x.predicted,x.reason]))}</details></html>`;
await fs.writeFile(path.join(root,'quality-report.html'),html,'utf8');
console.log(JSON.stringify({workbook:path.join(out,'quality-evaluation.xlsx'),html:path.join(root,'quality-report.html'),errorRows:errorRows.length}));
