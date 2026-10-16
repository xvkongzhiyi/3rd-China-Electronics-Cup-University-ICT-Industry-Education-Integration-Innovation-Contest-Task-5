"""Expose model row-count variation; do not confuse parser equality with accuracy."""
import sqlite3,json,argparse
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--tags',nargs='+',default=['final-cold-100','final-parallel-100','final-exact-100']);args=p.parse_args()
root=Path(__file__).resolve().parents[1];tags=args.tags;counts={};dbs={}
for tag in tags:
 db=sqlite3.connect('file:'+str(root/'artifacts'/(tag+'-runtime')/'backend/data/app.db')+'?mode=ro',uri=True);db.row_factory=sqlite3.Row;dbs[tag]=db
 counts[tag]={r[0]:r[1] for r in db.execute("select p.source_uuid,count(i.id) from project p left join procurement_package k on k.project_id=p.id left join line_item i on i.package_id=k.id and i.record_type='actual_award' where p.batch_id=1 group by p.source_uuid")}
different=[{'uuid':uid,'counts':{t:counts[t].get(uid,0) for t in tags}} for uid in sorted(set().union(*(set(v) for v in counts.values()))) if len({counts[t].get(uid,0) for t in tags})>1]
different.sort(key=lambda r:max(r['counts'].values())-min(r['counts'].values()),reverse=True)
report={'kind':'repeated same-input model output count stability, not semantic accuracy','totals':{t:sum(v.values()) for t,v in counts.items()},'notices_with_different_actual_row_counts':len(different),'differences':different,'official_score':None,'note':'Identical parser outputs do not make model responses deterministic. Different counts alone cannot identify false positives or omissions.'}
(root/'artifacts/full-input-audit/model-count-stability.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False))
for r in different[:2]:
 states={t:[dict(x) for x in dbs[t].execute("select p.notice_type,k.package_key,k.status,i.record_type,count(i.id) n from project p join procurement_package k on k.project_id=p.id left join line_item i on i.package_id=k.id where p.batch_id=1 and p.source_uuid=? group by k.id,i.record_type",(r['uuid'],))] for t in tags}
 print(json.dumps({'uuid':r['uuid'],'states':states},ensure_ascii=False))
 db=dbs[tags[-1]];rows=[dict(x) for x in db.execute("select i.raw_name,d.filename evidence_file from line_item i join procurement_package k on k.id=i.package_id join project p on p.id=k.project_id left join document_fragment f on f.id=i.evidence_id left join source_document d on d.id=f.document_id where p.batch_id=1 and p.source_uuid=? and i.record_type='actual_award'",(r['uuid'],))]
 print(json.dumps({'uuid':r['uuid'],'latest_items':rows[:45]},ensure_ascii=False))
