"""Correct source-checklist ambiguities without reading system predictions.

The original reference is immutable. Every excluded/recomputed field is logged.
This remains a positive HTML consistency checklist, never full accuracy gold.
"""
import hashlib,json,re,copy
from decimal import Decimal,InvalidOperation
from pathlib import Path
from datetime import datetime,timezone

root=Path(__file__).resolve().parents[1];folder=root/'artifacts/full-html-source-check'
source=folder/'reference.json';target=folder/'reference-v2.json'
assert not target.exists(),'Frozen reference must not be overwritten'
raw=source.read_bytes();assert hashlib.sha256(raw).hexdigest()==source.with_suffix('.sha256').read_text().strip()
value=json.loads(raw);result=copy.deepcopy(value);items=[];changes=[]
def norm(s):return re.sub(r'\s+','',s).replace('（','(').replace('）',')')
for row in result['items']:
 h=[norm(s) for s in row['raw_headers']];name=norm(row['name'])
 if name in h or re.search(r'详见|见附件|见报价|见投标文件|未披露|未公示|^[/—-]+$',name):
  changes.append({'source':row['source'],'action':'exclude_row','reason':'header or disclosure pointer is not a literal item name','original':row});continue
 if 'model' in row['fields'] and '规格型号' not in h:
  changes.append({'source':row['source'],'action':'exclude_field','field':'model','original':row['fields'].pop('model'),'reason':'specification requirement is not unambiguous model identity'})
 if 'brand' in row['fields'] and re.search(r'(?:型号|规格)\s*[:：]',row['fields']['brand']):
  changes.append({'source':row['source'],'action':'exclude_field','field':'brand','original':row['fields'].pop('brand'),'reason':'composite brand/model cell requires separate semantic annotation'})
 for field,prefixes in [('unit_price_fen',['单价']),('total_price_fen',['总价','金额','明细报价'])]:
  indices=[i for i,s in enumerate(h) if any(s==k or s.startswith(k+'(') for k in prefixes)]
  if not indices:continue
  i=indices[0];header=h[i];text=row['raw_cells'][i].strip();units=re.findall(r'亿元|万元|元',header)
  table_units=set(re.findall(r'亿元|万元|元',' '.join(h)));unit=units[0] if units else next(iter(table_units)) if len(table_units)==1 else None
  old=row['fields'].get(field);new=None
  match=re.fullmatch(r'[¥￥]?\s*([\d,，]+(?:\.\d+)?)\s*(亿元|万元|元)?',text)
  if match and unit and not re.search(r'%|折|费率|下浮|优惠率',header):
   try:new=int(Decimal(match[1].replace(',','').replace('，',''))*{'元':100,'万元':1000000,'亿元':10000000000}[match[2] or unit])
   except InvalidOperation:pass
  if old!=new:
   changes.append({'source':row['source'],'action':'recompute_field','field':field,'original':old,'corrected':new,'reason':'currency and price semantics must follow the specific column'})
   if new is None:row['fields'].pop(field,None)
   else:row['fields'][field]=new
 items.append(row)
result['items']=items;result['created_utc']=datetime.now(timezone.utc).isoformat();result['revision']='v2-source-only-ambiguity-corrections'
result['parent_sha256']=hashlib.sha256(raw).hexdigest();result['predictions_read']=False;result['revision_log']=changes
encoded=json.dumps(result,ensure_ascii=False,indent=2).encode();target.write_bytes(encoded);target.with_suffix('.sha256').write_text(hashlib.sha256(encoded).hexdigest()+'\n')
print(json.dumps({'item_rows':len(items),'positive_facts':sum(len(r['fields']) for r in items),'changes':len(changes),'sha256':hashlib.sha256(encoded).hexdigest()}))
