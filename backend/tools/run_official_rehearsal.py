"""Frozen ~100-notice rehearsal with official timing and usable-result checks."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import zipfile
from datetime import datetime,timezone
from pathlib import Path

import httpx
from app.core.config import get_settings
from app.evaluation.official import protocol_report
from run_benchmark import DEV,VALIDATION,subset


def main():
    p=argparse.ArgumentParser();p.add_argument('--count',type=int,default=100);p.add_argument('--seed',default='20261015')
    p.add_argument('--tag',default='luna-xhigh-100');p.add_argument('--prepare-only',action='store_true')
    p.add_argument('--batch-id',type=int);p.add_argument('--manifest');p.add_argument('--url',default='http://127.0.0.1:18081')
    args=p.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}',args.tag):raise SystemExit('Invalid report tag')
    root=Path(__file__).resolve().parents[2];out=root/'backend/artifacts'/args.tag;out.mkdir(parents=True,exist_ok=True)
    html=next(root.glob('*html*.zip'));attachments=root/'datasets/attachments.zip'
    if args.manifest:manifest=json.loads(Path(args.manifest).read_text(encoding='utf-8'))
    else:
        with zipfile.ZipFile(html) as z:ids={Path(v.filename).stem for v in z.infolist() if v.filename.lower().endswith('.html')}
        candidates=ids-set(DEV)-set(VALIDATION)
        selected=sorted(candidates,key=lambda v:hashlib.sha256((args.seed+':'+v).encode()).hexdigest())[:args.count]
        if len(selected)!=args.count or not 1<=args.count<=len(candidates):raise SystemExit('Invalid sample count')
        manifest={'source':'public_official_input_dataset','hidden_official_test':False,'seed':args.seed,
                  'selection':'sha256(seed:uuid), excludes prior 25 development and 5 validation notices',
                  'excluded_prior_sample_count':30,'count':len(selected),'uuids':selected}
    manifest_raw=json.dumps(manifest,ensure_ascii=False,indent=2).encode()
    ids=manifest['uuids']
    if len(ids)!=len(set(ids)) or len(ids)!=manifest['count'] or not all(re.fullmatch(r't\d+_\d+',v) for v in ids):
        raise SystemExit('Invalid frozen UUID manifest')
    if (out/'uploaded.json').exists() and not args.prepare_only and not args.batch_id:
        raise SystemExit('Run tag already uploaded; use --batch-id to resume or a new --tag')
    (out/'input-manifest.json').write_bytes(manifest_raw)
    if args.prepare_only:print(json.dumps({'manifest':str(out/'input-manifest.json'),'count':manifest['count']}));return
    s=get_settings()
    metadata={'actual_model':s.model_name,'provider':s.model_provider,'reasoning_effort':s.model_reasoning_effort,
              'evaluation_proxy_for':s.model_evaluation_proxy_for or None,'deepseek_equivalence_claimed':False,
              'manifest_sha256':hashlib.sha256(manifest_raw).hexdigest()}
    metadata['git_commit']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    metadata['working_tree_dirty']=bool(subprocess.check_output(['git','status','--porcelain','--','backend'],cwd=root,text=True).strip())
    saved_metadata=out/'run-metadata.json'
    if args.batch_id and saved_metadata.exists():metadata=json.loads(saved_metadata.read_text(encoding='utf-8'))
    elif not args.batch_id:saved_metadata.write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    with httpx.Client(base_url=args.url,timeout=600) as c:
        if args.batch_id:
            bid=args.batch_id
            from sqlalchemy import select
            from app.core.database import SessionLocal
            from app.models import IngestionJob
            with SessionLocal() as db:jid=db.scalar(select(IngestionJob.id).where(IngestionJob.batch_id==bid))
            from app.services.ingestion import source_entries
            if set(source_entries(s.upload_dir/str(bid)/'html.zip','.html'))!=set(ids):
                raise SystemExit('Uploaded batch does not match the frozen manifest')
        else:
            fixture=root/'backend/data/fixtures'/args.tag;fixture.mkdir(parents=True,exist_ok=True)
            hp=fixture/'html.zip';ap=fixture/'attachments.zip'
            subset(html,hp,manifest['uuids']);subset(attachments,ap,manifest['uuids'])
            with hp.open('rb') as hf,ap.open('rb') as af:
                r=c.post('/api/v1/batches',data={'name':args.tag,'batch_type':'evaluation'},
                         files={'html_zip':('html.zip',hf,'application/zip'),'attachment_zip':('attachments.zip',af,'application/zip')})
            r.raise_for_status();uploaded=r.json();bid=uploaded['batch_id'];jid=uploaded['job_id']
            if uploaded['html_count']!=manifest['count']:raise SystemExit('Uploaded count differs from manifest')
            (out/'uploaded.json').write_text(json.dumps(uploaded,indent=2),encoding='utf-8')
        print(json.dumps({'batch_id':bid,'job_id':jid,**metadata}),flush=True)
        previous=None
        while True:
            try:
                r=c.get(f'/api/v1/jobs/{jid}');r.raise_for_status();job=r.json()
            except httpx.TransportError:
                print('monitor_transport_retry',flush=True);time.sleep(5);continue
            state=(job['status'],job['processed'],job['failed'])
            if state!=previous:print(json.dumps(job,ensure_ascii=False),flush=True);previous=state
            (out/'progress.json').write_text(json.dumps(job,indent=2),encoding='utf-8')
            if job['status'] in {'completed','failed'}:break
            time.sleep(3)
        q=c.get(f'/api/v1/batches/{bid}/quality');q.raise_for_status();quality=q.json()
        x=c.get(f'/api/v1/batches/{bid}/export.xlsx');x.raise_for_status()
        projects=c.get('/api/v1/projects',params={'batch_id':bid});projects.raise_for_status()
        items=c.get('/api/v1/items',params={'batch_id':bid});items.raise_for_status()
        report=protocol_report(job,quality,x.content)
        actual_models=quality.get('models',[])
        metadata['matches_recorded_extractions']=all(v[0]==metadata['actual_model'] and v[1]==metadata['reasoning_effort'] for v in actual_models) and bool(actual_models)
        report.update({'batch_id':bid,'run_metadata':metadata,'job':job,'quality':quality,
                       'sample_purpose':manifest.get('purpose','public_100_rehearsal'),
                       'availability_verified_at':datetime.now(timezone.utc).isoformat(),
                       'query_and_export_available':True,'frontend_render_verified':False})
        (out/'results.xlsx').write_bytes(x.content)
        (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'report':str(out/'report.json'),'batch_id':bid,'processing_speed':report['processing_speed'],
                      'failed':job['failed'],'actual_items':quality['actual_items'],'official_points':None},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
