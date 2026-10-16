"""Reproducible, source-reviewed extraction self-test; never an official score."""
from pathlib import Path
from collections import Counter,defaultdict
from decimal import Decimal,InvalidOperation
from itertools import permutations
from datetime import datetime,timezone
import json,unicodedata,re,hashlib,argparse

ROOT=Path(__file__).resolve().parents[1]/'artifacts/quality-eval-v1'
parser=argparse.ArgumentParser();parser.add_argument('--reference',type=Path,default=ROOT/'reference-v1.json');parser.add_argument('--prediction',type=Path,default=ROOT/'predictions-v1.json');parser.add_argument('--output',type=Path,default=ROOT/'quality-report.json')
args=parser.parse_args()
reference=json.loads(args.reference.read_text(encoding='utf-8'))
prediction=json.loads(args.prediction.read_text(encoding='utf-8'))
failed_ids={x['source_uuid'] for x in prediction['checkpoints'] if x['status']=='failed'}
digest=hashlib.sha256(args.reference.read_bytes()).hexdigest()
assert digest==args.reference.with_suffix('.sha256').read_text().split()[0]
assert prediction['reference_sha256'] in {digest,reference.get('parent_sha256')}
FIELDS=reference['rules']['primary_fields']
def text(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',str(s))) if s is not None else None
def number(s):
 if s is None:return None
 try:return str(Decimal(str(s)).normalize())
 except InvalidOperation:return str(s)
def value(x,f):return number(x.get(f)) if f=='quantity' else text(x.get(f))
def equal(g,p,f):
 if f=='quantity' and g.get('quantity_alternatives'):
  return value(p,f) in [number(q) for q in g['quantity_alternatives']]
 return value(g,f)==value(p,f)
def package(uid,key):
 possible={a['package'] for a in reference['awards'] if a['uuid']==uid}
 if len(possible)==1:return next(iter(possible))
 m=re.search(r'(\d+)',str(key));return str(int(m[1])) if m else 'UNMAPPED:'+str(key)
def metrics(c):
 c={k:c.get(k,0) for k in ('tp','fp','fn')};tp,fp,fn=c.values()
 return {**c,'precision':tp/(tp+fp) if tp+fp else None,'recall':tp/(tp+fn) if tp+fn else None,'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None}
P=[]
for p in prediction['items']:
 if p['record_type']!='actual_award':continue
 P.append({'uuid':p['uuid'],'package':package(p['uuid'],p['package']),'id':p['id'],
  'name':p['raw_name'],'category':p['category'],'brand':p['brand_raw'],'model':p['model_raw'],
  'quantity':p['quantity_value'],'unit':p['quantity_unit'],
  'unit_price_fen':p['unit_price_fen'],'total_price_fen':p['total_price_fen']})
actual_ids={x['uuid'] for x in reference['items']}
gold=defaultdict(list);pred=defaultdict(list)
for x in reference['items']:gold[(x['uuid'],x['package'],text(x['name']))].append(x)
for x in P:
 if x['uuid'] in actual_ids:pred[(x['uuid'],x['package'],text(x['name']))].append(x)
counts=defaultdict(Counter);by_notice=defaultdict(Counter);errors=[];units=[];row_counts=Counter()
def record(g,p):
 uid=(g or p)['uuid'];name=(g or p)['name'];pkg=(g or p)['package'];row_counts['matched' if g and p else 'missing' if g else 'extra']+=1
 for f in FIELDS:
  if g and f in g.get('excluded_fields',[]):continue
  gv=g.get(f) if g else None;pv=p.get(f) if p else None
  if gv is None and pv is None:continue
  if gv is not None and pv is not None and equal(g,p,f):
   counts[f]['tp']+=1;by_notice[uid]['tp']+=1;continue
  kind='wrong_value' if gv is not None and pv is not None else 'missing_value' if gv is not None else 'unsupported_value'
  if gv is not None:counts[f]['fn']+=1;by_notice[uid]['fn']+=1
  if pv is not None:counts[f]['fp']+=1;by_notice[uid]['fp']+=1
  errors.append({'uuid':uid,'package':pkg,'name':name,'field':f,'expected':gv,'predicted':pv,'kind':kind,
   'reason':'整篇失败，未入库' if not p and uid in failed_ids else '整行缺失' if not p else '字段漏填' if pv is None else '不一致/多填',
   'source':g.get('source','') if g else '', 'attachment_source':g.get('attachment_source','') if g else ''})
 if g and p and g.get('unit') is not None and text(g['unit'])!=text(p.get('unit')):
  units.append({'uuid':uid,'name':name,'expected':g['unit'],'predicted':p.get('unit'),'source':g['source']})

for key in sorted(set(gold)|set(pred)):
 gs=gold[key];ps=pred[key]
 if len(gs)>8 or len(ps)>8:raise ValueError('duplicate group too large for exhaustive matching')
 # Name/package identity is fixed; optimize only ambiguity among exact duplicate names.
 if gs and ps:
  if len(gs)<=len(ps):
   options=(((i,j) for i,j in enumerate(order)) for order in permutations(range(len(ps)),len(gs)))
  else:options=(((i,j) for j,i in enumerate(order)) for order in permutations(range(len(gs)),len(ps)))
  best=[];score=-1
  for pairs in options:
   pairs=list(pairs);s=sum(sum(g.get(f) is not None and f not in g.get('excluded_fields',[]) and equal(g,p,f) for f in FIELDS) for i,j in pairs for g,p in [(gs[i],ps[j])])
   if s>score:best=pairs;score=s
  usedg={i for i,j in best};usedp={j for i,j in best}
  for i,j in best:record(gs[i],ps[j])
  for i,g in enumerate(gs):
   if i not in usedg:record(g,None)
  for j,p in enumerate(ps):
   if j not in usedp:record(None,p)
 else:
  for g in gs:record(g,None)
  for p in ps:record(None,p)

all_counts=sum(counts.values(),Counter())
successful_ids={x['source_uuid'] for x in prediction['checkpoints'] if x['status']=='completed'}
successful_counts=sum((v for k,v in by_notice.items() if k in successful_ids),Counter())
def set_score(g,p):
 return {**metrics(Counter(tp=len(g&p),fp=len(p-g),fn=len(g-p))),
  'missing':[list(x) for x in sorted(g-p)],'extra':[list(x) for x in sorted(p-g)]}
buyer_gold={(x['uuid'],text(x['purchaser'])) for x in reference['projects']}
buyer_pred={(x['source_uuid'],text(x['purchaser'])) for x in prediction['projects'] if x['purchaser']}
award_gold={(x['uuid'],x['package'],text(x['supplier'])) for x in reference['awards']}
award_pred={(x['uuid'],package(x['uuid'],x['package']),text(x['supplier'])) for x in prediction['awards']}
bid_ids={x['uuid'] for x in reference['bids']}
bid_gold={(x['uuid'],x['package'],text(x['bidder'])) for x in reference['bids']}
bid_pred={(x['uuid'],package(x['uuid'],x['package']),text(x['bidder'])) for x in prediction['bids'] if x['uuid'] in bid_ids}
money_gold={(x['uuid'],x['package'],text(x['supplier']),x['amount_fen']) for x in reference['awards'] if x['amount_scorable']}
money_ids={x['uuid'] for x in reference['awards'] if x['amount_scorable']}
money_pred={(x['uuid'],package(x['uuid'],x['package']),text(x['supplier']),x['amount_fen']) for x in prediction['awards'] if x['uuid'] in money_ids and x['amount_fen'] is not None}
special=[]
for case in reference['special_cases']:
 uid=case['uuid'];observed=[p for p in prediction['items'] if p['uuid']==uid and p['record_type']=='actual_award'];aw=[a for a in prediction['awards'] if a['uuid']==uid]
 named_observed=[i for i in observed if i['raw_name'] and i['raw_name'].strip()]
 scope_pass=not named_observed if uid=='t20260509_26538074' else not observed and all(a['amount_fen'] is None for a in aw)
 special.append({**case,'predicted_actual_item_count':len(observed),'predicted_actual_items':observed,
  'pricing_scope_pass':scope_pass,
  'predicted_award_amount_fen':[a['amount_fen'] for a in aw],
  'finding':('未编造商品名称；原文3个未命名行按预先口径不做主评分' if scope_pass else '输出了原文未给出的命名明细，需检查需求与成交混淆') if uid=='t20260509_26538074' else
   '已隔离非总价计价记录，未冒填实际成交总额或明细' if scope_pass else
   '折扣前基数被标成actual_award明细金额；中标总额本身为空' if uid=='t20260804_27068150' else
   '单价和模拟数量1被标成实际成交行；13000元单价被写成包成交金额，执行单价被写成明细总价'})

result={'created_utc':datetime.now(timezone.utc).isoformat(),'model':'gpt-5.6-luna','reasoning_effort':'xhigh',
 'reference_sha256':digest,'prediction_sha256':hashlib.sha256(args.prediction.read_bytes()).hexdigest(),
 'reference_corrections':reference.get('reference_corrections'),
 'official_score':None,'evaluation_type':'original first-pass self-test' if prediction.get('batch_id',4)==4 else 'development regression; not independent validation',
 'scope':{**reference['rules'],'prediction_batch_id':prediction.get('batch_id',4),'prediction_policy':prediction['source']},'sample_notices':12,'completed':len(successful_ids),'failed':12-len(successful_ids),
 'unambiguous_item_notices':len(actual_ids),'expected_actual_items':len(reference['items']),
 'predicted_actual_items_in_primary_scope':sum(p['uuid'] in actual_ids for p in P),
 'matched_actual_rows':row_counts['matched'],'missing_actual_rows':row_counts['missing'],'extra_actual_rows':row_counts['extra'],
 'primary_item_fields':metrics(all_counts),'per_field':{f:metrics(counts[f]) for f in FIELDS},
 'conditional_on_completed_notices':metrics(successful_counts),
 'per_notice':[{**x,'status':'completed' if x['uuid'] in successful_ids else 'failed',
  'expected_actual_items':sum(g['uuid']==x['uuid'] for g in reference['items']),
  'predicted_actual_items':sum(p['uuid']==x['uuid'] for p in P),
  'fields':metrics(by_notice[x['uuid']]) if x['uuid'] in actual_ids else None} for x in reference['projects']],
 'purchaser_relations':set_score(buyer_gold,buyer_pred),'award_supplier_relations':set_score(award_gold,award_pred),
 'award_amount_facts':set_score(money_gold,money_pred),'package_bidder_relations':set_score(bid_gold,bid_pred),
 'missing_units_on_matched_rows':units,'special_cases':special,
 'error_field_count':len(errors),'error_causes':dict(Counter(e['reason'] for e in errors)),
 'errors':errors}
assert result['primary_item_fields']['tp']+result['primary_item_fields']['fn']==sum(x.get(f) is not None and f not in x.get('excluded_fields',[]) for x in reference['items'] for f in FIELDS)
assert row_counts['matched']+row_counts['missing']==len(reference['items'])
args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k in ['sample_notices','completed','failed','expected_actual_items','matched_actual_rows','missing_actual_rows','primary_item_fields','per_field','conditional_on_completed_notices','error_causes','error_field_count']},ensure_ascii=False,indent=2))
