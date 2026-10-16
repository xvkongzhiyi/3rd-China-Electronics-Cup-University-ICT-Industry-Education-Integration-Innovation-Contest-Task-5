"""Compare frozen positive HTML facts to persisted outputs, without fake precision."""
import json,sqlite3,argparse,re,unicodedata,hashlib
from pathlib import Path
from collections import Counter,defaultdict
from decimal import Decimal
from datetime import datetime,timezone
p=argparse.ArgumentParser();p.add_argument('--batch-id',required=True,type=int);p.add_argument('--include-heldout',action='store_true');p.add_argument('--heldout-only',action='store_true');p.add_argument('--tag',required=True);p.add_argument('--database',type=Path);p.add_argument('--reference',type=Path);args=p.parse_args()
assert not (args.include_heldout and args.heldout_only)
root=Path(__file__).resolve().parents[1];path=root/'artifacts/full-html-source-check/reference.json'
path=args.reference or path
raw=path.read_bytes();assert hashlib.sha256(raw).hexdigest()==path.with_suffix('.sha256').read_text().strip()
reference=json.loads(raw);held={r['uuid'] for r in reference['projects'] if r['independent36']}
db=sqlite3.connect('file:'+str(args.database or root/'data/app.db')+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
def query(sql):return [dict(r) for r in db.execute(sql,(args.batch_id,))]
checkpoints=query('select source_uuid,status,error_code from announcement_result where batch_id=?')
done={r['source_uuid'] for r in checkpoints};considered=done&held if args.heldout_only else done if args.include_heldout else done-held
items=query('select p.source_uuid uuid,k.package_key package,i.* from line_item i join procurement_package k on k.id=i.package_id join project p on p.id=k.project_id where p.batch_id=?')
projects=query('select p.source_uuid uuid,p.raw_name title,o.canonical_name purchaser from project p left join organization o on o.id=p.purchaser_org_id where p.batch_id=?')
awards=query('select p.source_uuid uuid,o.canonical_name supplier,a.amount_fen from award a join procurement_package k on k.id=a.package_id join project p on p.id=k.project_id join organization o on o.id=a.supplier_org_id where p.batch_id=?')
def n(value):return re.sub(r'\s+','',unicodedata.normalize('NFKC',str(value))) if value is not None else None
def equal(field,a,b):
 if field=='quantity':
  try:return Decimal(a)==Decimal(b)
  except (TypeError,ValueError):return False
 return n(a)==n(b)
names=defaultdict(list)
for row in items:
 if row['uuid'] not in considered:continue
 names[(row['uuid'],n(row['raw_name']))].append(row)
mapping={'name':'raw_name','category':'category','brand':'brand_raw','model':'model_raw','quantity':'quantity_value','unit_price_fen':'unit_price_fen','total_price_fen':'total_price_fen'}
counts=defaultdict(Counter);errors=[];seen=set();row_count=Counter()
for row in reference['items']:
 if row['uuid'] not in considered:continue
 candidates=names[(row['uuid'],n(row['name']))]
 if row['package']:
  candidates=[c for c in candidates if (re.search(r'\d+',c['package']) and str(int(re.search(r'\d+',c['package'])[0]))==row['package']) or len({v['package'] for (uid,_),vs in names.items() if uid==row['uuid'] for v in vs})==1]
 row_count['matched_name' if candidates else 'missing_name']+=1
 for field,expected in row['fields'].items():
  key=(row['uuid'],row['package'],n(row['name']),field,n(expected))
  if key in seen:continue
  seen.add(key);counts[field]['expected']+=1
  if any(equal(field,expected,c[mapping[field]]) for c in candidates):counts[field]['matched']+=1
  else:errors.append({'uuid':row['uuid'],'name':row['name'],'package':row['package'],'field':field,'expected':expected,'observed':[c[mapping[field]] for c in candidates],'source':row['source']})
for field in counts:
 counts[field]['consistency']=counts[field]['matched']/counts[field]['expected']
buyer=Counter();ps={r['uuid']:r for r in projects};aset={(r['uuid'],n(r['supplier'])) for r in awards};award=Counter();buyer_errors=[];award_errors=[]
for row in reference['projects']:
 if row['uuid'] in considered and row['purchaser']:
  matched=row['uuid'] in ps and n(row['purchaser'])==n(ps[row['uuid']]['purchaser'])
  buyer['expected']+=1;buyer['matched']+=int(matched)
  if not matched:buyer_errors.append({'uuid':row['uuid'],'expected':row['purchaser'],'observed':ps.get(row['uuid'],{}).get('purchaser')})
for row in reference['awards']:
 if row['uuid'] in considered:
  matched=(row['uuid'],n(row['supplier'])) in aset;award['expected']+=1;award['matched']+=int(matched)
  if not matched:award_errors.append({'uuid':row['uuid'],'expected_supplier':row['supplier'],'source':row['source']})
result={'created_utc':datetime.now(timezone.utc).isoformat(),'kind':'positive-source-consistency-not-official-accuracy','batch_id':args.batch_id,
 'reference_sha256':hashlib.sha256(raw).hexdigest(),'completed_or_failed_notices_scored':len(considered),'total_reference_notices':len(held) if args.heldout_only else 1038,
 'heldout36_included':args.include_heldout or args.heldout_only,'heldout36_only':args.heldout_only,'scope':reference['scope'],'per_field':dict(counts),'rows':dict(row_count),
 'purchasers':dict(buyer),'winner_positive_relations':dict(award),'errors':errors,'purchaser_errors':buyer_errors,'winner_errors':award_errors,'official_score':None,'overall_precision':None}
out=root/'artifacts'/args.tag;out.mkdir(exist_ok=True);(out/'source-consistency.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k not in {'errors','purchaser_errors','winner_errors'}},ensure_ascii=False))
