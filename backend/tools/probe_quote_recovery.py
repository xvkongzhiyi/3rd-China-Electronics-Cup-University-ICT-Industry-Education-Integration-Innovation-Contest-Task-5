"""Read-only replay of source quotation reconciliation, with no model/gold reads."""
import argparse,json
from decimal import Decimal
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.database import build_engine
from app.models import SourceDocument,DocumentFragment
from app.extraction.contracts import Extraction,PackageData,ItemData,AwardData
from app.extraction.quote_reconciler import reconcile_quotes
from app.extraction.normalizer import money_fen

p=argparse.ArgumentParser();p.add_argument('--database',required=True);p.add_argument('--prediction',required=True,type=Path);p.add_argument('--uuid',required=True);a=p.parse_args()
snapshot=json.loads(a.prediction.read_text());packages=[]
def price(v):return str(Decimal(v)/100)+'元' if v is not None else None
for pkg in snapshot['packages']:
 if pkg['uuid']!=a.uuid:continue
 packages.append(PackageData(key=pkg['package_key'],evidence_ids=[1],awards=[AwardData(supplier=r['supplier'],amount_raw=price(r['amount_fen']),evidence_ids=[r['evidence_id']]) for r in snapshot['awards'] if r['package_id']==pkg['id']],items=[ItemData(name=r['raw_name'],brand=r['brand_raw'],model=r['model_raw'],quantity_raw=r['quantity_raw'],unit_price_raw=price(r['unit_price_fen']),total_price_raw=price(r['total_price_fen']),amount_unit='元',evidence_ids=[r['evidence_id']]) for r in snapshot['items'] if r['package_id']==pkg['id']]))
def missing():return sum(getattr(r,k) is None for p in packages for r in p.items for k in ['unit_price_raw','total_price_raw'])
before=missing()
with Session(build_engine('sqlite:///'+str(Path(a.database).resolve()))) as db:
 ids=list(db.scalars(select(SourceDocument.id).where(SourceDocument.batch_id==snapshot['batch_id'],SourceDocument.source_uuid==a.uuid)))
 fs=db.scalars(select(DocumentFragment).where(DocumentFragment.document_id.in_(ids)).order_by(DocumentFragment.document_id,DocumentFragment.id)).all()
 issues=reconcile_quotes(Extraction(project_name='Source quotation replay',packages=packages),fs)
print(json.dumps({'missing_prices_before':before,'missing_prices_after':missing(),'issues':issues,'source_only':True,'model_calls':0,'reference_answers_used':False},ensure_ascii=False))
