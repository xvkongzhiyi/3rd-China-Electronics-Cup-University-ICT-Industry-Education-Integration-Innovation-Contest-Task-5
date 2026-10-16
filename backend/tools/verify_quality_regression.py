"""Independent fact reconciliation for the final development regression."""
import argparse,json,hashlib,re,unicodedata,io
from pathlib import Path
from decimal import Decimal
from collections import Counter
from datetime import datetime
from openpyxl import load_workbook
import httpx

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--folder',type=Path,required=True);parser.add_argument('--url',default='http://127.0.0.1:18081');args=parser.parse_args();folder=args.folder
 ref=json.loads((folder/'reference-v1.1.json').read_text(encoding='utf-8'));p=json.loads((folder/'predictions.json').read_text(encoding='utf-8'));q=json.loads((folder/'quality-report.json').read_text(encoding='utf-8'))
 norm=lambda v:re.sub(r'\s+','',unicodedata.normalize('NFKC',str(v))) if v is not None else None
 num=lambda v:str(Decimal(str(v)).normalize()) if v is not None else None
 gs=Counter();ps=Counter();scope={x['uuid'] for x in ref['items']};lookup={}
 for x in ref['items']:
  key=(x['uuid'],x['package'],norm(x['name']));lookup[key]=x
  for f in ref['rules']['primary_fields']:
   if x[f] is not None and f not in x['excluded_fields']:gs[key+(f,num(x[f]) if f=='quantity' else norm(x[f]))]+=1
 for x in p['items']:
  if x['record_type']!='actual_award' or x['uuid'] not in scope:continue
  possible={a['package'] for a in ref['awards'] if a['uuid']==x['uuid']}
  pkg=next(iter(possible)) if len(possible)==1 else str(int(re.search(r'\d+',x['package'])[0]))
  key=(x['uuid'],pkg,norm(x['raw_name']));g=lookup.get(key,{})
  for f,field in [('name','raw_name'),('category','category'),('brand','brand_raw'),('model','model_raw'),('quantity','quantity_value'),('unit_price_fen','unit_price_fen'),('total_price_fen','total_price_fen')]:
   v=x[field]
   if v is None or f in g.get('excluded_fields',[]):continue
   v=num(v) if f=='quantity' else norm(v)
   if f=='quantity' and v in [num(a) for a in g.get('quantity_alternatives',[])]:v=num(g['quantity'])
   ps[key+(f,v)]+=1
 counts=(sum((gs&ps).values()),sum((ps-gs).values()),sum((gs-ps).values()))
 assert counts==tuple(q['primary_item_fields'][f] for f in ('tp','fp','fn'))==(761,0,4),counts
 assert datetime.fromisoformat(ref['frozen_utc'])<datetime.fromisoformat(p['captured_utc'])
 assert q['reference_sha256']==hashlib.sha256((folder/'reference-v1.1.json').read_bytes()).hexdigest()
 with httpx.Client(base_url=args.url,timeout=60) as client:
  health=client.get('/api/v1/health/live');health.raise_for_status()
  items=client.get('/api/v1/items',params={'batch_id':p['batch_id'],'size':200});items.raise_for_status();items=items.json()
  assert items['total']==len(p['items'])
  assert sum(x['record_type']=='actual_award' for x in items['items'])==124
  output=client.get(f'/api/v1/batches/{p["batch_id"]}/export.xlsx');output.raise_for_status()
  book=load_workbook(io.BytesIO(output.content),data_only=True,read_only=True)
  exported={s.title:s.max_row-1 for s in book};assert exported=={'总表':16,'标的表':124,'投标人表':53},exported
  book.close()
 result={'independent_flat_fact_counts':dict(zip(['tp','fp','fn'],counts)),'actual_rows':124,'reference_frozen_before_capture':True,'api_and_export_checked':True,'exported_rows':exported,'remaining_field_errors':len(q['errors']),'scope_checks_pass':all(x['pricing_scope_pass'] for x in q['special_cases']),
  'files':{f:hashlib.sha256((folder/f).read_bytes()).hexdigest() for f in ['reference-v1.1.json','predictions.json','quality-report.json','results.xlsx','comparison.html']}}
 (folder/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
