"""Check every purchaser and bidder against an independent in-memory graph.

This verifies query arithmetic on persisted facts. It does not certify upstream
extraction accuracy or replace the organizer's hidden scenario references.
"""
import argparse,sqlite3,json,time,hashlib
from pathlib import Path
from collections import defaultdict,Counter
from itertools import combinations
from concurrent.futures import ThreadPoolExecutor,as_completed
import httpx

def main():
 p=argparse.ArgumentParser();p.add_argument('--batch-id',type=int,required=True);p.add_argument('--database',required=True)
 p.add_argument('--url',default='http://127.0.0.1:18081');p.add_argument('--out',required=True);p.add_argument('--pair-limit',type=int,default=256);a=p.parse_args()
 db=sqlite3.connect('file:'+str(Path(a.database).resolve())+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
 def rows(sql):return [dict(r) for r in db.execute(sql,(a.batch_id,))]
 names={r['id']:r['canonical_name'] for r in rows('select * from organization where batch_id=?')}
 projects={r['id']:r for r in rows('select * from project where batch_id=?')}
 packages={r['id']:r for r in rows('select k.* from procurement_package k join project p on p.id=k.project_id where p.batch_id=?')}
 awards=rows('select x.* from award x join procurement_package k on k.id=x.package_id join project p on p.id=k.project_id where p.batch_id=?')
 bids=rows('select x.* from bid_participation x join procurement_package k on k.id=x.package_id join project p on p.id=k.project_id where p.batch_id=?')
 products=rows("select s.organization_id,i.package_id,i.total_price_fen from product_supplier s join line_item i on i.id=s.line_item_id join procurement_package k on k.id=i.package_id join project p on p.id=k.project_id where p.batch_id=? and i.record_type='actual_award'")
 db.close();by_package=defaultdict(dict);award_groups=defaultdict(list);amounts={};purchaser_packages=defaultdict(set);supplier_packages=defaultdict(set)
 for b in bids:by_package[b['package_id']][b['bidder_org_id']]=b['result'];supplier_packages[b['bidder_org_id']].add(b['package_id'])
 for r in awards:award_groups[r['package_id']].append(r)
 for kid,k in packages.items():
  buyer=projects[k['project_id']]['purchaser_org_id'];purchaser_packages[buyer].add(kid)
  if k['award_amount_fen'] is not None:amounts[kid]=k['award_amount_fen']
  else:
   shared={r['amount_fen'] for r in award_groups[kid] if r['is_joint'] and r['amount_scope']=='package' and r['amount_fen'] is not None}
   amounts[kid]=sum(shared)+sum(r['amount_fen'] or 0 for r in award_groups[kid] if not(r['is_joint'] and r['amount_scope']=='package'))
 cases=[]
 def case(s,identity,path,data,body=None,check=None):cases.append({'scenario':s,'case_id':s+':'+str(identity),'path':path,'body':body,'expected_data':data,'check':check})
 def supplier_list(events):
  groups=defaultdict(list)
  for oid,kid,amount in events:groups[oid].append((kid,amount))
  return [dict(organization_id=oid,organization_name=names[oid],cooperation_count=len({k for k,v in es}),amount_fen=sum(v or 0 for k,v in es)) for oid,es in groups.items()]
 def legal_top(actual,expected):
  for section,rows in expected.items():
   got=actual[section];index={r['organization_id']:r for r in rows}
   if len(got)!=min(5,len(rows)) or len({r['organization_id'] for r in got})!=len(got):return False
   if any(index.get(r['organization_id'])!=r for r in got):return False
   rank=lambda r:(r['amount_fen'],r['cooperation_count'])
   if [rank(r) for r in got]!=sorted((rank(r) for r in got),reverse=True):return False
   if got:
    selected={r['organization_id'] for r in got};cut=rank(got[-1])
    if any(rank(r)>cut for r in rows if r['organization_id'] not in selected):return False
  return True
 for buyer,kids in purchaser_packages.items():
  if buyer is None:continue
  award_rows=supplier_list((r['supplier_org_id'],r['package_id'],r['amount_fen']) for r in awards if r['package_id'] in kids)
  product_rows=supplier_list((r['organization_id'],r['package_id'],r['total_price_fen']) for r in products if r['package_id'] in kids)
  case('S1',buyer,f'/analytics/purchasers/{buyer}/top-suppliers?batch_id={a.batch_id}',{'award_suppliers':award_rows,'product_suppliers':product_rows},check='legal_top')
  counts=Counter(oid for k in kids for oid in by_package[k]);pairs=Counter(pair for k in kids for pair in combinations(sorted(by_package[k]),2))
  frequent=[dict(organization_id=o,organization_name=names[o],package_count=n) for o,n in sorted(counts.items(),key=lambda r:(-r[1],names[r[0]]))[:100]]
  combined=[dict(organization_ids=list(pair),organization_names=[names[o] for o in pair],common_package_count=n) for pair,n in sorted(pairs.items(),key=lambda r:(-r[1],names[r[0][0]],names[r[0][1]]))[:100]]
  case('S2',buyer,f'/analytics/purchasers/{buyer}/frequent-bidders?batch_id={a.batch_id}&limit=100&combo_limit=100',{'bidders':frequent,'pairs':combined})
 for supplier,kids in supplier_packages.items():
  others={o for k in kids for o in by_package[k] if o!=supplier};entries=[]
  for o in others:
   common=kids&supplier_packages[o];entries.append(dict(organization_id=o,organization_name=names[o],common_package_count=len(common),related_award_amount_fen=sum(amounts[k] for k in common)))
  top=sorted(entries,key=lambda r:(-r['common_package_count'],r['organization_name']))[:100];all_rows=sorted(entries,key=lambda r:r['organization_name'])
  case('S3',supplier,f'/analytics/suppliers/{supplier}/co-bidders?batch_id={a.batch_id}&limit=100',{'top_co_bidders':top,'all_participants':all_rows})
 groups=set()
 for kids in purchaser_packages.values():
  winners={r['supplier_org_id'] for r in awards if r['package_id'] in kids}
  groups.update(combinations(sorted(winners),2))
 for participants in by_package.values():
  groups.update(combinations(sorted(participants),2))
  if len(participants)>=3:groups.add(tuple(sorted(participants)[:3]))
 selected=sorted(groups,key=lambda g:hashlib.sha256(('real-scenarios-v1:'+','.join(map(str,g))).encode()).hexdigest())[:a.pair_limit]
 all_suppliers=sorted(supplier_packages)
 if len(all_suppliers)>1:selected+=list(dict.fromkeys((all_suppliers[i],all_suppliers[-i-1]) for i in range(min(16,len(all_suppliers)//2))))
 for group in selected:
  common=[]
  for buyer,kids in purchaser_packages.items():
   if buyer is None:continue
   winning={o:[r for r in awards if r['supplier_org_id']==o and r['package_id'] in kids] for o in group}
   if not all(winning.values()):continue
   per=[dict(supplier_id=o,supplier_name=names[o],cooperation_count=len({r['package_id'] for r in winning[o]}),amount_fen=sum(r['amount_fen'] or 0 for r in winning[o])) for o in group]
   relevant={r['package_id'] for es in winning.values() for r in es}
   common.append(dict(purchaser_id=buyer,purchaser_name=names[buyer],per_supplier=per,selected_supplier_amount_fen=sum(amounts[k] for k in relevant)))
  common.sort(key=lambda r:r['purchaser_name']);body={'batch_id':a.batch_id,'supplier_ids':list(group),'page':1,'size':20}
  case('S4',group,'/analytics/common-purchasers',common,body=body)
  kids=set.intersection(*(supplier_packages.get(o,set()) for o in group));events=[]
  for k in sorted(kids,key=lambda k:(projects[packages[k]['project_id']]['raw_name'],packages[k]['package_key']))[:20]:
   pkg=packages[k];project=projects[pkg['project_id']];buyer=project['purchaser_org_id']
   events.append(dict(package_id=k,package_key=pkg['package_key'],project_id=project['id'],project_name=project['raw_name'],purchaser_id=buyer,purchaser_name=names.get(buyer),award_amount_fen=amounts[k],supplier_results=[dict(supplier_id=o,supplier_name=names[o],result=by_package[k][o]) for o in group]))
  case('S5',group,'/analytics/joint-bids',dict(total=len(kids),page=1,size=20,joint_package_count=len(kids),award_amount_fen=sum(amounts[k] for k in kids),items=events),body=body)
 out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
 (out/'expected-cases.json').write_text(json.dumps([{k:v for k,v in c.items() if k!='check'} for c in cases],ensure_ascii=False),encoding='utf-8')
 def run(c):
  start=time.perf_counter()
  try:
   with httpx.Client(base_url=a.url,timeout=60,trust_env=False) as client:
    response=client.post('/api/v1'+c['path'],json=c['body']) if c['body'] else client.get('/api/v1'+c['path']);response.raise_for_status();actual=response.json()['data']
   passed=legal_top(actual,c['expected_data']) if c['check']=='legal_top' else actual==c['expected_data']
   return {'case_id':c['case_id'],'scenario':c['scenario'],'passed':passed,'http_ms':round((time.perf_counter()-start)*1000,3),'actual_data':actual,'error':None}
  except Exception as e:return {'case_id':c['case_id'],'scenario':c['scenario'],'passed':False,'error':type(e).__name__}
 results=[]
 with ThreadPoolExecutor(max_workers=8) as pool:
  for future in as_completed([pool.submit(run,c) for c in cases]):results.append(future.result())
 totals={s:{'cases':sum(r['scenario']==s for r in results),'passed':sum(r['scenario']==s and r['passed'] for r in results)} for s in ['S1','S2','S3','S4','S5']}
 summary={'kind':'independent graph arithmetic check on real persisted data','batch_id':a.batch_id,'official_score':None,'extraction_accuracy_verified':False,'database':str(Path(a.database).resolve()),'scenarios':totals,'all_passed':all(r['passed'] for r in results),'cases':len(results)}
 (out/'actual-cases.json').write_text(json.dumps(results,ensure_ascii=False),encoding='utf-8');(out/'report.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
