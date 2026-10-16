"""Revalidate every notice in an isolated DB, retaining original first-pass facts.

Original model JSON is replayed against complete source evidence. Only invalid
or absent model outputs require another real model call. No reference answers
or expected field values are read by this tool.
"""
import argparse,json,sqlite3,time,zipfile,hashlib,traceback
from pathlib import Path
from collections import defaultdict,Counter
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
from datetime import datetime,timezone
from sqlalchemy import select,delete,func
from sqlalchemy.orm import sessionmaker
from app.core.config import get_settings
from app.core.database import build_engine
from app.models import SourceDocument,DocumentFragment,Project,AnnouncementResult,IngestionJob,DatasetBatch,ExtractionRun,utcnow
from app.parsers.html import parse_html
from app.extraction.contracts import Extraction
from app.extraction.validator import validate_extraction
from app.extraction.structured import try_structured
from app.extraction.candidate_locator import locate_candidates
from app.extraction.llm_client import LLMClient
from app.services.ingestion import persist_extraction,source_entries,snapshot_fragments
from app.services.quality import batch_quality
from app.services.export_xlsx import export_workbook
from app.services.native_table_refresh import refresh_native_tables

def model_payload(value):
 if 'output' in value:
  try:return json.loads(value['output'])
  except (ValueError,TypeError):return None
 return value.get('result')

def references(value):
 return {i for p in value.get('packages',[]) for row in [p]+p.get('awards',[])+p.get('bids',[])+p.get('items',[]) for i in row.get('evidence_ids',[])}

def main():
 p=argparse.ArgumentParser();p.add_argument('--batch-id',required=True,type=int);p.add_argument('--tag',required=True)
 p.add_argument('--wait',action='store_true');p.add_argument('--fresh-model',action='store_true');p.add_argument('--manifest',type=Path)
 p.add_argument('--live-backend',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--concurrency',type=int,default=16)
 p.add_argument('--source-database',type=Path)
 p.add_argument('--fresh-uuids-manifest',type=Path,help='Regenerate interpretation only for notices with newly readable source evidence')
 p.add_argument('--skip-native-refresh',action='store_true',help='Reuse previously refreshed native grids; verify their source filter first')
 p.add_argument('--no-model',action='store_true',help='Require source replay; never issue additional inference')
 args=p.parse_args();root=args.live_backend.resolve();out=root/'artifacts'/args.tag;out.mkdir(exist_ok=True)
 fresh_uuids=set(json.loads(args.fresh_uuids_manifest.read_text())['uuids']) if args.fresh_uuids_manifest else set()
 assert not(args.no_model and (args.fresh_model or fresh_uuids))
 database=out/'app.db';state=out/'refinement-state.json';assert not database.exists(),'Existing candidate DB; use a new tag'
 while True:
  live=sqlite3.connect('file:'+str(args.source_database or root/'data/app.db')+'?mode=ro',uri=True);live.row_factory=sqlite3.Row
  job=dict(live.execute('select * from ingestion_job where batch_id=? order by id desc limit 1',(args.batch_id,)).fetchone())
  source_ready=True
  if args.skip_native_refresh:
   report=args.source_database.parent/'refinement-report.json' if args.source_database else None
   source_ready=bool(report and report.exists() and json.loads(report.read_text())['notices']==1038)
  if source_ready and job['status'] in {'completed','failed'} and job['processed']==job['total']:break
  live.close()
  if not args.wait:raise SystemExit('Original full pass must finish first')
  state.write_text(json.dumps({'stage':'waiting_for_original_full_pass','job':job},indent=2),encoding='utf-8');time.sleep(30)
 target=sqlite3.connect(database);live.backup(target);target.close();live.close()
 from alembic.config import Config
 from alembic import command
 code=Path(__file__).resolve().parents[1];migration=Config(str(code/'alembic.ini'))
 migration.set_main_option('script_location',str(code/'alembic'))
 migration.attributes['database_url_override']='sqlite:///'+str(database)
 command.upgrade(migration,'head')
 factory=sessionmaker(build_engine('sqlite:///'+str(database)),autoflush=False,expire_on_commit=False)
 with factory() as db:
  current=db.scalar(select(IngestionJob).where(IngestionJob.batch_id==args.batch_id).order_by(IngestionJob.id.desc()))
  current.status='processing';current.current_stage='revalidating_sources';current.finished_at=None;db.commit()
 s=get_settings().model_copy(update={'cache_dir':(root/'data/cache').resolve(),'upload_dir':(root/'data/uploads').resolve(),
    'model_max_concurrency':args.concurrency})
 client=LLMClient(s);original={};model_index=defaultdict(list);candidate_files=[]
 with factory() as db:
  original={r.source_uuid:{'status':r.status,'duration_ms':r.duration_ms,'error_code':r.error_code} for r in db.scalars(select(AnnouncementResult).where(AnnouncementResult.batch_id==args.batch_id))}
  titles={}
  for r in db.scalars(select(Project).where(Project.batch_id==args.batch_id)):titles.setdefault(r.raw_name,set()).add(r.source_uuid)
  for file in (s.cache_dir/str(args.batch_id)/'llm').glob('*.json'):
   try:
    if file.name.endswith('.mapping.json'):continue
    value=json.loads(file.read_text());payload=model_payload(value)
    if not payload or not isinstance(payload,dict):continue
    # Fresh v7 caches use local aliases internally; this index is for the
    # original global-ID responses only.
    mapping=file.with_name(file.name.split('.')[0]+'.mapping.json')
    if mapping.exists():
     reverse={int(k):v for k,v in json.loads(mapping.read_text())['local_to_source'].items()}
     for package in payload.get('packages',[]):
      for row in [package]+package.get('awards',[])+package.get('bids',[])+package.get('items',[]):
       row['evidence_ids']=[reverse.get(i,-abs(i)-1) for i in row.get('evidence_ids',[])]
    elif value.get('metrics',{}).get('prompt_version') not in {None,'v5','v6'}:continue
    candidate_files.append((file,value,payload,references(payload)))
   except (ValueError,TypeError,KeyError):continue
  wanted=set().union(*(r[3] for r in candidate_files)) if candidate_files else set();known={}
  ordered=sorted(wanted)
  for offset in range(0,len(ordered),800):
   known.update(db.execute(select(DocumentFragment.id,SourceDocument.source_uuid).join(SourceDocument).where(SourceDocument.batch_id==args.batch_id,DocumentFragment.id.in_(ordered[offset:offset+800]))).all())
  for file,value,payload,ids in candidate_files:
   votes=Counter(known[i] for i in ids if i in known)
   uid=votes.most_common(1)[0][0] if votes else None
   if uid:model_index[uid].append((file,value,payload))
  db.commit()
 manifest=json.loads(args.manifest.read_text())['uuids'] if args.manifest else None
 archive=s.upload_dir/str(args.batch_id)/'html.zip';entries=source_entries(archive,'.html');ids=sorted(set(entries)&set(manifest)) if manifest else sorted(entries)
 attachment_path=s.upload_dir/str(args.batch_id)/'attachments.zip'
 attachment_zip=zipfile.ZipFile(attachment_path) if attachment_path.exists() else None
 attachment_entries=source_entries(attachment_path,'.zip') if attachment_zip else {}
 started=time.monotonic();stats=Counter();pending={};failures=[];records=[]
 def progress(stage):
  value={'stage':stage,'notices':len(ids),'processed':len(records),'statistics':dict(stats),'failed':len(failures),'seconds':round(time.monotonic()-started,2)}
  state.write_text(json.dumps(value,indent=2),encoding='utf-8');print(json.dumps(value),flush=True)
 def save(db,uid,result,metrics,fragments,doc_id,elapsed):
  prior=db.scalar(select(Project).where(Project.batch_id==args.batch_id,Project.source_uuid==uid))
  if prior is not None:db.delete(prior);db.flush()
  db.execute(delete(AnnouncementResult).where(AnnouncementResult.batch_id==args.batch_id,AnnouncementResult.source_uuid==uid));db.flush()
  persist_extraction(db,args.batch_id,uid,result,fragments,doc_id,metrics)
  row=db.scalar(select(AnnouncementResult).where(AnnouncementResult.batch_id==args.batch_id,AnnouncementResult.source_uuid==uid))
  row.duration_ms=original.get(uid,{}).get('duration_ms',0)+round(elapsed*1000);db.commit()
 def consume(db,completed):
  for future in completed:
   uid,fragments,doc_id,t0=pending.pop(future)
   try:
    result,metrics=future.result();save(db,uid,result,metrics,fragments,doc_id,time.monotonic()-t0);stats['fresh_model_success']+=1
    records.append({'uuid':uid,'status':'completed','mode':'fresh_model','original':original.get(uid)})
   except Exception as exc:
    db.rollback();stats['refinement_failure']+=1;failures.append({'uuid':uid,'error':type(exc).__name__+':'+str(exc)[:500]})
    prior=db.scalar(select(Project).where(Project.batch_id==args.batch_id,Project.source_uuid==uid))
    if prior is not None:db.delete(prior)
    row=db.scalar(select(AnnouncementResult).where(AnnouncementResult.batch_id==args.batch_id,AnnouncementResult.source_uuid==uid))
    if row is None:row=AnnouncementResult(batch_id=args.batch_id,source_uuid=uid,status='failed');db.add(row)
    row.status='failed';row.error_code='REFINEMENT_FAILED:'+type(exc).__name__;db.commit()
    records.append({'uuid':uid,'status':'failed','original':original.get(uid)})
   progress('refining')
 with factory() as db,zipfile.ZipFile(archive) as html_zip,ThreadPoolExecutor(max_workers=args.concurrency) as pool:
  for uid in ids:
   t0=time.monotonic();ds=db.scalars(select(SourceDocument).where(SourceDocument.batch_id==args.batch_id,SourceDocument.source_uuid==uid).order_by(SourceDocument.id)).all()
   fs=db.scalars(select(DocumentFragment).where(DocumentFragment.document_id.in_([d.id for d in ds])).order_by(DocumentFragment.document_id,DocumentFragment.id)).all()
   primary=next((d for d in ds if d.kind=='html'),None)
   if primary is None:
    failures.append({'uuid':uid,'error':'PRIMARY_HTML_NOT_PARSED'});records.append({'uuid':uid,'status':'failed'});continue
   existing={(f.dom_path,f.table_no,f.row_no,f.page_no):f for f in fs if f.document_id==primary.id}
   for parsed in parse_html(html_zip.read(entries[uid])).fragments:
    key=(parsed.dom_path,parsed.table_no,parsed.row_no,parsed.page_no)
    if key in existing:
     f=existing[key];f.text=parsed.text;f.bbox_json=parsed.bbox_json
    else:db.add(DocumentFragment(document_id=primary.id,**parsed.__dict__));stats['html_fragments_recovered']+=1
   db.add(ExtractionRun(document_id=primary.id,stage='parse',parser='html_prose_upgrade',status='parsed',cache_hit=False,
       duration_ms=round((time.monotonic()-t0)*1000),metrics_json=json.dumps({'parser_version':'html-layout-v2','source_reparse':True,'retained_existing_evidence_ids':True})))
   db.commit()
   if args.skip_native_refresh:
    from app.services.native_table_refresh import native_meta
    assert all(native_meta(f).get('source_filter')=='horizontal-native-text' for f in fs if native_meta(f)), 'Refresh original PDF tables before reusing source grids'
    native_stats={}
   else:native_stats=refresh_native_tables(db,ds,fs,attachment_zip.read(attachment_entries[uid]) if uid in attachment_entries else None,s)
   stats.update({'native_rows_'+k:v for k,v in native_stats.items()});db.commit()
   fs=db.scalars(select(DocumentFragment).where(DocumentFragment.document_id.in_([d.id for d in ds])).order_by(DocumentFragment.document_id,DocumentFragment.id)).all()
   best=None
   if not args.fresh_model and uid not in fresh_uuids:
    # Prefer raw model JSON, so earlier deterministic post-processing errors
    # cannot survive merely because they were stored in an old success cache.
    candidates=sorted(model_index.get(uid,[]),key=lambda r:('output' in r[1],r[0].stat().st_mtime,r[1].get('attempt',0)),reverse=True)
    for file,value,payload in candidates:
     try:
      result,issues=validate_extraction(Extraction.model_validate(payload),fs)
      metrics={**value.get('metrics',{}),'model':s.model_name,'provider':s.model_provider,'reasoning_effort':s.model_reasoning_effort,
       'version':s.model_version,'parameter_scale':s.model_parameter_scale,'evaluation_proxy_for':s.model_evaluation_proxy_for or None,
       'prompt_version':'source-response-revalidated','cache_hit':True,'attempts':0,'duration_ms':round((time.monotonic()-t0)*1000),
       'competition_compliant':s.competition_model_compliant,'validation_issues':issues,'source_replay':str(file.relative_to(root))}
      best=(result,metrics);break
     except Exception:continue
    if best is None:
     try:best=try_structured(fs,ds)
     except Exception:best=None
   if best is not None:
    try:
     save(db,uid,best[0],best[1],fs,primary.id,time.monotonic()-t0);stats['source_replay_success']+=1
     records.append({'uuid':uid,'status':'completed','mode':'source_replay','original':original.get(uid)})
    except Exception as exc:
     db.rollback();best=None
   if best is None:
    if args.no_model:raise RuntimeError('Source replay failed under --no-model for '+uid)
    text,_,_=locate_candidates(fs,{d.id:d for d in ds},s.model_candidate_chars)
    frozen=snapshot_fragments(fs)
    pending[pool.submit(client.extract,text,args.batch_id,frozen)]=(uid,frozen,primary.id,t0);stats['fresh_model_submitted']+=1
   if len(pending)>=args.concurrency:
    completed,_=wait(pending,return_when=FIRST_COMPLETED);consume(db,completed)
   if len(records)%10==0:progress('refining')
  while pending:
   completed,_=wait(pending,return_when=FIRST_COMPLETED);consume(db,completed)
  current=db.scalar(select(IngestionJob).where(IngestionJob.batch_id==args.batch_id).order_by(IngestionJob.id.desc()))
  current.status='completed' if not failures else 'failed';current.current_stage='refined_v7';current.finished_at=utcnow()
  current.processed=len(ids);current.total=len(ids);current.failed=len(failures)
  db.get(DatasetBatch,args.batch_id).status=current.status;db.commit()
  quality=batch_quality(db,args.batch_id);(out/'quality.json').write_text(json.dumps(quality,ensure_ascii=False,indent=2),encoding='utf-8')
  (out/'results.xlsx').write_bytes(export_workbook(db,args.batch_id))
 result={'kind':'all-notice source revalidation and targeted model repair','official_score':None,'batch_id':args.batch_id,'notices':len(ids),
  'elapsed_seconds':time.monotonic()-started,'statistics':dict(stats),'records':records,'failures':failures,'reference_answers_used':False,
  'original_database_preserved':str(args.source_database or root/'data/app.db'),'candidate_database':str(database),'original_job':job,
  'source_code_commit':(Path(__file__).resolve().parents[1]/'.source-commit').read_text().strip() if (Path(__file__).resolve().parents[1]/'.source-commit').exists() else 'development-working-tree'}
 (out/'refinement-report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');progress('completed')
 if attachment_zip:attachment_zip.close()

if __name__=='__main__':main()
