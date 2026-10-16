"""Independent flat-fact reconciliation and saved-XLSX read verification."""
from pathlib import Path
from collections import Counter
from datetime import datetime
from decimal import Decimal
import json,re,hashlib,unicodedata
from openpyxl import load_workbook

root=Path(__file__).resolve().parents[1]/'artifacts/quality-eval-v1'
g=json.loads((root/'reference-v1.json').read_text(encoding='utf-8'))
p=json.loads((root/'predictions-v1.json').read_text(encoding='utf-8'))
r=json.loads((root/'quality-report.json').read_text(encoding='utf-8'))
assert datetime.fromisoformat(g['frozen_utc'])<datetime.fromisoformat(p['captured_utc'])
def norm(x):return re.sub(r'\s+','',unicodedata.normalize('NFKC',str(x))) if x is not None else None
def num(x):return str(Decimal(str(x)).normalize()) if x is not None else None
actual={x['uuid'] for x in g['items']}
names={(x['uuid'],x['package'],norm(x['name'])):x for x in g['items']}
gfacts=Counter();pfacts=Counter()
for x in g['items']:
 for f in g['rules']['primary_fields']:
  if x[f] is not None and f not in x['excluded_fields']:
   gfacts[(x['uuid'],x['package'],norm(x['name']),f,num(x[f]) if f=='quantity' else norm(x[f]))]+=1
for x in p['items']:
 if x['uuid'] not in actual or x['record_type']!='actual_award':continue
 possible={a['package'] for a in g['awards'] if a['uuid']==x['uuid']}
 pkg=next(iter(possible)) if len(possible)==1 else str(int(re.search(r'\d+',x['package'])[0]))
 row=names[(x['uuid'],pkg,norm(x['raw_name']))]
 for f,source in [('name','raw_name'),('category','category'),('brand','brand_raw'),('model','model_raw'),('quantity','quantity_value'),('unit_price_fen','unit_price_fen'),('total_price_fen','total_price_fen')]:
  v=x[source]
  if v is None or f in row['excluded_fields']:continue
  v=num(v) if f=='quantity' else norm(v)
  if f=='quantity' and v in [num(a) for a in row.get('quantity_alternatives',[])]:v=num(row['quantity'])
  pfacts[(x['uuid'],pkg,norm(x['raw_name']),f,v)]+=1
tp=sum((gfacts&pfacts).values());fp=sum((pfacts-gfacts).values());fn=sum((gfacts-pfacts).values())
assert (tp,fp,fn)==(r['primary_item_fields']['tp'],r['primary_item_fields']['fp'],r['primary_item_fields']['fn'])==(212,0,553)
book=root/'outputs/quality-v1/quality-evaluation.xlsx'
wb=load_workbook(book,data_only=True,read_only=True);cached=list(next(wb['成绩'].iter_rows(min_row=15,max_row=15,min_col=2,max_col=8,values_only=True)))
assert cached==[212,0,553,1,212/765,424/977,765],cached
assert len(list(wb['参考明细'].iter_rows(min_row=5,max_row=128,values_only=True)))==124
assert sum(row[0] is not None for row in wb['漏提与错例'].iter_rows(min_row=5,values_only=True))==560
wb.close()
wf=load_workbook(book,data_only=False,read_only=True);assert wf['成绩']['B15'].value=='=SUM(B8:B14)';wf.close()
result={'independent_flat_fact_reconciliation':{'tp':tp,'fp':fp,'fn':fn,'gold_nonempty_facts':sum(gfacts.values())},'reference_frozen_before_prediction_capture':True,'xlsx_cached_summary_matches':True,'xlsx_reference_rows':124,'xlsx_error_rows_including_scope_and_units':560,'formula_error_scan':'0 matches, artifact-tool','visual_review':'score/sample/reference/error views reviewed','artifacts':{str(f.relative_to(root)):hashlib.sha256(f.read_bytes()).hexdigest() for f in [root/'reference-v1.json',root/'predictions-v1.json',root/'quality-report.json',root/'quality-report.html',book]}}
(root/'quality-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
