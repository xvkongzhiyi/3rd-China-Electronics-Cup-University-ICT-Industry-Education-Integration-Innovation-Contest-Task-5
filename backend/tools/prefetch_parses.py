"""Overlap immutable parser work with the active full-run model stage.

No DB facts are written and no model is called. Timing starts within the already
running ingestion clock. Workers import the explicitly pinned parser snapshot.
"""
import argparse,json,sqlite3,time,zipfile,os
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
from multiprocessing import get_context
from datetime import datetime,timezone
from app.core.config import get_settings
from app.parsers.archive import walk_archive

def initialize():
 for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[key]='1'
 import pymupdf
 pymupdf.TOOLS.mupdf_display_errors(False);pymupdf.TOOLS.mupdf_display_warnings(False)

def parse_one(data,name,settings,batch):
 from app.parsers.registry import parse_document
 r=parse_document(data,name,settings,batch)
 return {'cache_hit':r.metrics.get('cache_hit',False),'parser':r.metrics.get('parser'),'duration_ms':r.metrics.get('duration_ms'),
         'ocr_pages':r.metrics.get('ocr_pages',0),'warnings':r.warnings,'fragments':len(r.fragments)}

def main():
 p=argparse.ArgumentParser();p.add_argument('--batch-id',required=True,type=int);p.add_argument('--workers',type=int,default=6);args=p.parse_args()
 root=Path.cwd();s=get_settings();out=root/'artifacts/full-v6-all';started=datetime.now(timezone.utc).isoformat();t0=time.monotonic()
 db=sqlite3.connect('file:'+str(root/'data/app.db')+'?mode=ro',uri=True)
 done={r[0] for r in db.execute('select source_uuid from announcement_result where batch_id=?',(args.batch_id,))};db.close()
 inv=json.loads((root/'artifacts/full-input-audit/inventory.json').read_text());cost={r['uuid']:sum(f.get('scan_pages',0)*5+f.get('pages',0)*.02 for f in r['attachments']) for r in inv['records']}
 scan={f['sha256']:f.get('scan_pages',0) for r in inv['records'] for f in r['attachments']}
 import hashlib
 records=[];pending={};stats={'submitted':0,'completed':0,'cache_hits':0,'errors':0,'ocr_pages':0}
 def consume(completed):
  for future in completed:
   uid,name=pending.pop(future)
   try:
    result=future.result();stats['completed']+=1;stats['cache_hits']+=result['cache_hit'];stats['ocr_pages']+=result['ocr_pages'];records.append({'uuid':uid,'name':name,**result})
   except Exception as exc:stats['errors']+=1;records.append({'uuid':uid,'name':name,'error':type(exc).__name__})
  if len(records)%25==0:
   (out/'prefetch-progress.json').write_text(json.dumps({'started_utc':started,'seconds':time.monotonic()-t0,**stats}),encoding='utf-8');print(json.dumps(stats),flush=True)
 with zipfile.ZipFile(s.upload_dir/str(args.batch_id)/'attachments.zip') as archive,ProcessPoolExecutor(max_workers=args.workers,mp_context=get_context('spawn'),initializer=initialize) as pool:
  entries={Path(e.filename).stem:e for e in archive.infolist() if not e.is_dir()}
  ids=sorted(set(entries)-done,key=lambda uid:-cost.get(uid,0))
  for uid in ids:
   leaves=list(walk_archive(archive.read(entries[uid]),s));leaves.sort(key=lambda leaf:-scan.get(hashlib.sha256(leaf.data).hexdigest(),0))
   for leaf in leaves:
    if leaf.kind not in {'pdf','docx','doc','xlsx','xls','image'}:continue
    while len(pending)>=args.workers*2:
     completed,_=wait(pending,return_when=FIRST_COMPLETED);consume(completed)
    pending[pool.submit(parse_one,leaf.data,leaf.name,s,args.batch_id)]=(uid,leaf.name);stats['submitted']+=1
   # Do not keep scheduling once ingestion has naturally reached its end.
   db=sqlite3.connect('file:'+str(root/'data/app.db')+'?mode=ro',uri=True)
   state=db.execute('select status from ingestion_job where batch_id=? order by id desc limit 1',(args.batch_id,)).fetchone()[0];db.close()
   if state in {'completed','failed'}:break
  while pending:
   completed,_=wait(pending,return_when=FIRST_COMPLETED);consume(completed)
 result={'kind':'parser prefetch inside the running ingestion clock','parser_snapshot_commit':'7dd3fa0','started_utc':started,'elapsed_seconds':time.monotonic()-t0,'workers':args.workers,'model_calls':0,'statistics':stats,'records':records}
 (out/'prefetch-report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(stats),flush=True)

if __name__=='__main__':main()
