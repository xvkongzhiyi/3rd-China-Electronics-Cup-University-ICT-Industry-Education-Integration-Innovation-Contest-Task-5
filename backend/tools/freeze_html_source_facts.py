"""Freeze positive original HTML facts, independently of app code and predictions.

This is a source consistency checklist, not complete annotation of attachments.
Undisclosed fields and attachment-only records are outside this diagnostic.
"""
import json,re,hashlib,unicodedata
from pathlib import Path
from decimal import Decimal,InvalidOperation
from datetime import datetime,timezone

root=Path(__file__).resolve().parents[1];audit=root/'artifacts/full-input-audit'
out=root/'artifacts/full-html-source-check';out.mkdir(exist_ok=True)
target=out/'reference.json'
if target.exists():raise SystemExit('Frozen reference exists; do not overwrite')
inventory=json.loads((audit/'inventory.json').read_text(encoding='utf-8'))
held=set(json.loads((audit/'independent-review-manifest.json').read_text(encoding='utf-8'))['uuids'])
def norm(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s or ''))
def disclosed(s):return bool(s and not re.search(r'详见|见附件|见报价|未披露|未公示|以.*为准|^[/—-]+$',s))
def amount(s,unit=None):
 if not s or re.search(r'%|折|费率|下浮',s):return None
 unit='亿元' if '亿元' in s else '万元' if '万元' in s else '元' if '元' in s else unit
 if unit is None:return None
 if not re.fullmatch(r'[¥￥]?\s*[\d,，]+(?:\.\d+)?\s*(?:亿元|万元|元)?',s):return None
 try:return int(Decimal(re.search(r'[\d,，]+(?:\.\d+)?',s)[0].replace(',','').replace('，',''))*{'元':100,'万元':1000000,'亿元':10000000000}[unit])
 except (InvalidOperation,ValueError):return None
projects=[];items=[];unnamed=[];awards=[];bids=[]
for r in inventory['records']:
 uid=r['uuid'];project={'uuid':uid,'title':r['title'],'purchaser':r['purchaser'],'source_sha256':r['html_sha256'],'independent36':uid in held}
 projects.append(project)
 for t in r['tables']:
  if not t['rows']:continue
  headers=[norm(h) for h in t['rows'][0]]
  def cell(row,keys):
   for k in keys:
    for h,v in zip(headers,row):
     if h==k or h.startswith(k+'('):return v.strip() or None
  is_item=any(h in headers for h in ['采购标的','货物名称','服务名称','工程名称','商品名称','标的名称','名称']) and any(h in headers for h in ['品牌','规格型号','规格要求','服务范围','施工范围','服务要求'])
  for ri,row in enumerate(t['rows'][1:],1):
   if len(row)!=len(headers):continue
   location=f'{uid}.html table[{t["table"]}] row[{ri}]'
   code=cell(row,['品目号']);package=code.split('-')[0] if code and re.fullmatch(r'\d+(?:-\d+)+',code) else None
   vendor=cell(row,['供应商名称','中标供应商名称','供应商'])
   award_raw=cell(row,['中标(成交)金额','中标金额','成交金额'])
   if vendor and award_raw:
    unit='亿元' if any('亿元' in h for h in headers) else '万元' if any('万元' in h for h in headers) else '元' if any('元' in h for h in headers) else None
    awards.append(dict(uuid=uid,supplier=vendor,amount_fen=amount(award_raw,unit),source=location))
   if not is_item:continue
   name=cell(row,['报价明细内容','采购标的','货物名称','服务名称','工程名称','商品名称','标的名称','名称'])
   if not name:
    unnamed.append(dict(uuid=uid,source=location));continue
   fact=dict(uuid=uid,package=package,name=name,source=location,raw_headers=t['rows'][0],raw_cells=row,fields={'name':name})
   for field,keys in [('category',['品目名称','品目编号及品目名称']),('brand',['品牌']),('model',['规格型号','规格要求'])]:
    v=cell(row,keys)
    if disclosed(v):fact['fields'][field]=v
   q=cell(row,['数量/单位','数量'])
   if q:
    m=re.fullmatch(r'([\d,，]+(?:\.\d+)?)\s*([^\d]*)',q)
    if m:
     fact['fields']['quantity']=str(Decimal(m[1].replace(',','').replace('，','')))
     fact['unit']=m[2].strip('()（） ') or cell(row,['单位','计量单位'])
   currency='亿元' if any('亿元' in h for h in headers) else '万元' if any('万元' in h for h in headers) else '元' if any('元' in h for h in headers) else None
   for field,keys in [('unit_price_fen',['单价']),('total_price_fen',['总价','金额','明细报价'])]:
    v=amount(cell(row,keys),currency)
    if v is not None:fact['fields'][field]=v
   items.append(fact)
reference={'created_utc':datetime.now(timezone.utc).isoformat(),'kind':'positive_original_html_source_facts',
 'official_reference':False,'app_code_imported':False,'predictions_read':False,
 'scope':'Only positive disclosed HTML facts; attachment-only facts, null correctness and overall precision are not measured.',
 'projects':projects,'items':items,'unnamed_source_rows':unnamed,'awards':awards}
raw=json.dumps(reference,ensure_ascii=False,indent=2).encode();target.write_bytes(raw)
target.with_suffix('.sha256').write_text(hashlib.sha256(raw).hexdigest()+'\n')
print(json.dumps({'notices':len(projects),'item_rows':len(items),'positive_item_facts':sum(len(i['fields']) for i in items),'unnamed_rows':len(unnamed),'award_rows':len(awards),'independent36_rows':sum(i['uuid'] in held for i in items),'sha256':hashlib.sha256(raw).hexdigest()}))
