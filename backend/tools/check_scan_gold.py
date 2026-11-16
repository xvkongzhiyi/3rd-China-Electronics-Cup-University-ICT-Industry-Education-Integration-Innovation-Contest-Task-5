import json
from decimal import Decimal
from pathlib import Path
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import LineItem,ProcurementPackage,Project
from app.extraction.normalizer import normalized_text

gold=json.loads(Path('tests/fixtures/scan-gold.json').read_text(encoding='utf-8'))
report={'source_uuid':gold['source_uuid'],'scope':gold['scope'],'items':[],'correct_fields':0,'total_fields':0}
with SessionLocal() as db:
    rows=db.scalars(select(LineItem).join(ProcurementPackage).join(Project).where(Project.batch_id==2,
        Project.source_uuid==gold['source_uuid'],LineItem.record_type=='actual_award')).all()
    for expected in gold['items']:
        found=[r for r in rows if normalized_text(r.raw_name)==normalized_text(expected['name'])]
        entry={'name':expected['name'],'matching_rows':len(found),'checks':{}}
        for field,value in expected.items():
            actual=getattr(found[0],{'name':'raw_name','brand':'brand_raw','model':'model_raw'}.get(field,field)) if len(found)==1 else None
            good=(Decimal(actual)==Decimal(value)) if field=='quantity_value' and actual is not None else normalized_text(actual)==normalized_text(value) if isinstance(value,str) else actual==value
            if not found:good=False
            entry['checks'][field]={'expected':value,'actual':actual,'match':good}
            report['correct_fields']+=int(good);report['total_fields']+=1
        report['items'].append(entry)
Path('artifacts/scan-gold-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False))
