"""Measure five real API scenarios and verify batch isolation and output contracts."""
import argparse
import io
import json
import statistics
import time
from pathlib import Path

import httpx
from openpyxl import load_workbook
from sqlalchemy import select, func
from app.core.database import SessionLocal
from app.models import Award, BidParticipation, Organization, ProcurementPackage, Project
from app.services.export_xlsx import HEADERS
from app.services.quality import percentile

p=argparse.ArgumentParser();p.add_argument('--batch-id',type=int,required=True);args=p.parse_args();bid=args.batch_id
with SessionLocal() as db:
    purchaser=db.scalar(select(Project.purchaser_org_id).join(ProcurementPackage).join(BidParticipation)
        .where(Project.batch_id==bid,Project.purchaser_org_id.is_not(None))
        .group_by(Project.purchaser_org_id).order_by(func.count(BidParticipation.id).desc()).limit(1))
    package=db.scalar(select(BidParticipation.package_id).join(ProcurementPackage).join(Project)
        .where(Project.batch_id==bid).group_by(BidParticipation.package_id)
        .having(func.count(BidParticipation.id)>=2).order_by(func.count(BidParticipation.id).desc()).limit(1))
    suppliers=list(db.scalars(select(BidParticipation.bidder_org_id).where(BidParticipation.package_id==package).limit(2)))
    winner=db.scalar(select(Award.supplier_org_id).where(Award.package_id==package).limit(1)) or suppliers[0]
    # A distinct batch's organization must fail every batch-scoped analytics check.
    foreign=db.scalar(select(Organization.id).where(Organization.batch_id!=bid).limit(1))
    expected_count=db.scalar(select(func.count()).select_from(Project).where(Project.batch_id==bid))
    # Independently grouped SQL verifies the S1 winner ranking and sums.
    s1_expected=db.execute(select(Award.supplier_org_id,func.count(func.distinct(Award.package_id)),func.sum(Award.amount_fen))
        .join(ProcurementPackage).join(Project).where(Project.batch_id==bid,Project.purchaser_org_id==purchaser)
        .group_by(Award.supplier_org_id).order_by(func.coalesce(func.sum(Award.amount_fen),0).desc(),func.count(func.distinct(Award.package_id)).desc())).all()
requests=[('S1','GET',f'/analytics/purchasers/{purchaser}/top-suppliers',{'batch_id':bid}),
    ('S2','GET',f'/analytics/purchasers/{purchaser}/frequent-bidders',{'batch_id':bid}),
    ('S3','GET',f'/analytics/suppliers/{winner}/co-bidders',{'batch_id':bid}),
    ('S4','POST','/analytics/common-purchasers',{'batch_id':bid,'supplier_ids':suppliers}),
    ('S5','POST','/analytics/joint-bids',{'batch_id':bid,'supplier_ids':suppliers})]
report={'batch_id':bid,'samples_per_scenario':20,'scenarios':{}}
with httpx.Client(base_url='http://127.0.0.1:18081/api/v1',timeout=30) as client:
    for name,method,url,payload in requests:
        samples=[];sql=[]
        for _ in range(20):
            start=time.perf_counter();r=client.request(method,url,**({'params':payload} if method=='GET' else {'json':payload}))
            r.raise_for_status();data=r.json();samples.append((time.perf_counter()-start)*1000);sql.append(data['query_ms'])
        report['scenarios'][name]={'http_mean_ms':round(statistics.mean(samples),3),'http_p95_ms':round(percentile(samples),3),
            'server_query_mean_ms':round(statistics.mean(sql),3),'data':data['data']}
        if name=='S1':
            actual=[(x['organization_id'],x['cooperation_count'],x['amount_fen']) for x in data['data']['award_suppliers']]
            expected={x[0]:(x[0],x[1],x[2] or 0) for x in s1_expected}
            assert len(actual)==min(5,len(expected)) and all(expected.get(x[0])==x for x in actual)
            rank=lambda x:(x[2],x[1])
            assert list(map(rank,actual))==sorted(map(rank,actual),reverse=True)
            if actual:
                selected={x[0] for x in actual};cut=rank(actual[-1])
                assert all(rank(x)<=cut for oid,x in expected.items() if oid not in selected)
    assert client.get('/projects',params={'batch_id':bid}).json()['total']==expected_count
    if foreign:
        r=client.get(f'/analytics/suppliers/{foreign}/co-bidders',params={'batch_id':bid})
        assert r.status_code==422;report['cross_batch_rejected']=True
    raw=client.get(f'/batches/{bid}/export.xlsx');raw.raise_for_status()
    book=load_workbook(io.BytesIO(raw.content),data_only=True)
    for sheet in book:assert [c.value for c in sheet[1]]==HEADERS[sheet.title]
    report['xlsx_rows']={s.title:s.max_row-1 for s in book}
    report['measures_frontend_render_time']=False
    target=Path('artifacts')/f'api-verification-{bid}.json'
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    Path('artifacts/openapi.json').write_text(json.dumps(httpx.get('http://127.0.0.1:18081/openapi.json').json(),ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='scenarios'},ensure_ascii=False))
print(json.dumps({k:{x:y for x,y in v.items() if x!='data'} for k,v in report['scenarios'].items()},ensure_ascii=False))
