"""Evaluate known official requirements; unavailable official scores stay null."""
import argparse
import hashlib
import json
from pathlib import Path

import httpx
from app.evaluation.official import protocol_report,compare_workbooks,compare_scenarios


def read(path):return json.loads(Path(path).read_text(encoding='utf-8')) if path else None


def main():
    p=argparse.ArgumentParser();p.add_argument('--batch-id',type=int,required=True)
    p.add_argument('--url',default='http://127.0.0.1:18081');p.add_argument('--output',required=True)
    p.add_argument('--official-metrics');p.add_argument('--reference-xlsx');p.add_argument('--scenario-reference')
    p.add_argument('--browser-traces');args=p.parse_args()
    with httpx.Client(base_url=args.url,timeout=120) as c:
        from sqlalchemy import select
        from app.core.database import SessionLocal
        from app.models import IngestionJob,Organization
        with SessionLocal() as db:
            jid=db.scalar(select(IngestionJob.id).where(IngestionJob.batch_id==args.batch_id))
            def org(name):
                ids=list(db.scalars(select(Organization.id).where(Organization.batch_id==args.batch_id,Organization.canonical_name==name)))
                if len(ids)!=1:raise ValueError('Reference entity must exist uniquely in the selected batch')
                return ids[0]
            job=c.get(f'/api/v1/jobs/{jid}');job.raise_for_status()
            quality=c.get(f'/api/v1/batches/{args.batch_id}/quality');quality.raise_for_status()
            export=c.get(f'/api/v1/batches/{args.batch_id}/export.xlsx');export.raise_for_status()
            report=protocol_report(job.json(),quality.json(),export.content,read(args.official_metrics),read(args.browser_traces))
            report['batch_id']=args.batch_id
            if args.reference_xlsx:
                report['reference_workbook_diagnostic']=compare_workbooks(Path(args.reference_xlsx).read_bytes(),export.content)
            reference=read(args.scenario_reference)
            if reference:
                actual={};cases=reference['cases']
                for case in cases:
                    s=case['scenario'];payload={'batch_id':args.batch_id}
                    if s in {'S1','S2'}:
                        route='top-suppliers' if s=='S1' else 'frequent-bidders'
                        r=c.get(f'/api/v1/analytics/purchasers/{org(case["purchaser"])}/{route}',params=payload)
                    elif s=='S3':r=c.get(f'/api/v1/analytics/suppliers/{org(case["supplier"])}/co-bidders',params=payload)
                    else:
                        payload['supplier_ids']=[org(v) for v in case['suppliers']]
                        r=c.post('/api/v1/analytics/'+('common-purchasers' if s=='S4' else 'joint-bids'),json=payload)
                    r.raise_for_status();actual[case['case_id']]=r.json()['data']
                report['business_scenarios']=compare_scenarios(cases,actual)
                report['business_scenarios']['reference_provenance']=reference.get('provenance','unspecified')
    report['provided_evidence_sha256']={key:hashlib.sha256(Path(value).read_bytes()).hexdigest()
        for key,value in vars(args).items() if key in {'official_metrics','reference_xlsx','scenario_reference','browser_traces'} and value}
    target=Path(args.output);target.parent.mkdir(exist_ok=True,parents=True)
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'batch_id':args.batch_id,'output':str(target),'official_points':None,
                      'processing_speed':report['processing_speed'],'output_contract_passed':report['output_contract']['passed']},ensure_ascii=False))


if __name__=='__main__':main()
