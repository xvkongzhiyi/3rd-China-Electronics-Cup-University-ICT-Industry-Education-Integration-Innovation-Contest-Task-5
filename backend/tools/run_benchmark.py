"""Exercise real HTTP upload -> worker -> query -> evidence -> XLSX on official data."""
import argparse
import io
import json
import time
import zipfile
from pathlib import Path

import httpx
from openpyxl import load_workbook

DEV = ['t20260206_26154828','t20260610_26722229','t20260508_26523610',
 't20260202_26139731','t20260206_26155241','t20260203_26146584','t20260209_26162287',
 't20260509_26531865','t20260306_26240985','t20260408_26372711','t20260202_26140551',
 't20260604_26690792','t20260803_27063002','t20260701_26855068','t20260612_26742543',
 't20260610_26722986','t20260508_26525340','t20260806_27081462','t20260602_26672990',
 't20260811_27108823','t20260202_26139917','t20260202_26140259','t20260203_26142958',
 't20260204_26147947','t20260206_26157964']
VALIDATION = ['t20260212_26175022','t20260306_26239179','t20260703_26870819',
              't20260812_27118438','t20260905_27275031']


def subset(source, target, ids):
    count = 0
    ids=set(ids)
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(target, 'w', zipfile.ZIP_STORED) as dst:
        for f in src.infolist():
            if not f.is_dir() and Path(f.filename).stem in ids:
                dst.writestr(Path(f.filename).name, src.read(f)); count += 1
    return count


def main():
    p = argparse.ArgumentParser();p.add_argument('--split', choices=['smoke','dev','validation','baseline'],default='smoke')
    p.add_argument('--url', default='http://127.0.0.1:18081');p.add_argument('--batch-id', type=int)
    args = p.parse_args();root=Path(__file__).resolve().parents[2];out=root/'backend/artifacts';out.mkdir(exist_ok=True)
    selected = DEV if args.split=='dev' else VALIDATION if args.split=='validation' else [DEV[0],DEV[3],DEV[10]]
    html_source = next(root.glob('*html*.zip')); attachments=root/'datasets/attachments.zip'
    with httpx.Client(base_url=args.url,timeout=300) as client:
        if args.batch_id:
            bid=args.batch_id
            batches=client.get('/api/v1/batches').json()
            from app.core.database import SessionLocal
            from app.models import IngestionJob
            from sqlalchemy import select
            with SessionLocal() as db: jid=db.scalar(select(IngestionJob.id).where(IngestionJob.batch_id==bid))
        else:
            fixture=root/'backend/data/fixtures';fixture.mkdir(parents=True,exist_ok=True)
            if args.split=='baseline': html_path=html_source;attachment_path=attachments
            else:
                html_path=fixture/(args.split+'-html.zip');attachment_path=fixture/(args.split+'-attachments.zip')
                subset(html_source,html_path,selected);acount=subset(attachments,attachment_path,selected)
            with html_path.open('rb') as hf, attachment_path.open('rb') as af:
                response=client.post('/api/v1/batches',data={'name':'official-'+args.split,'batch_type':'baseline' if args.split=='baseline' else 'evaluation'},
                    files={'html_zip':('html.zip',hf,'application/zip'),'attachment_zip':('attachments.zip',af,'application/zip')})
            response.raise_for_status();payload=response.json();bid=payload['batch_id'];jid=payload['job_id'];print('uploaded',payload,flush=True)
        last=None;start=time.perf_counter()
        while True:
            r=client.get(f'/api/v1/jobs/{jid}');r.raise_for_status();job=r.json()
            state=(job['status'],job['processed'],job['failed'],job['current_stage'])
            if state!=last: print('job',job,flush=True);last=state
            if job['status'] in {'completed','failed'}:break
            time.sleep(5)
        quality=client.get(f'/api/v1/batches/{bid}/quality').json()
        quality['job']=job;quality['http_wait_seconds']=round(time.perf_counter()-start,2)
        projects=client.get('/api/v1/projects',params={'batch_id':bid}).json()
        items=client.get('/api/v1/items',params={'batch_id':bid}).json()
        if items['items']:
            detail=client.get('/api/v1/items/'+str(items['items'][0]['id'])).json()
            ev=client.get('/api/v1/evidence/'+str(detail['evidence_id']));quality['evidence_http_status']=ev.status_code
        export=client.get(f'/api/v1/batches/{bid}/export.xlsx');export.raise_for_status()
        (out/(args.split+'-results.xlsx')).write_bytes(export.content)
        workbook=load_workbook(io.BytesIO(export.content),data_only=True)
        quality['xlsx_rows']={s.title:s.max_row-1 for s in workbook}
        quality['project_query_total']=projects['total'];quality['item_query_total']=items['total']
        quality['batch_id']=bid
        (out/(args.split+'-report.json')).write_text(json.dumps(quality,ensure_ascii=False,indent=2),encoding='utf-8')
        print('RESULT',json.dumps(quality,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
