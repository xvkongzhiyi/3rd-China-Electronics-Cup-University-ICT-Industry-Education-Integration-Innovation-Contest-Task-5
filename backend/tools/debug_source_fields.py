"""Inspect a source-grounded recovery path without calling or modifying a model."""
import argparse,json
from pathlib import Path
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import SourceDocument,DocumentFragment
from app.extraction.contracts import Extraction,PackageData
from app.extraction.table_reconciler import reconcile_primary_tables,primary_rows
from app.extraction.validator import validate_extraction

p=argparse.ArgumentParser();p.add_argument('--batch-id',type=int,required=True);p.add_argument('--uuid',required=True);args=p.parse_args()
with SessionLocal() as db:
 docs=db.scalars(select(SourceDocument).where(SourceDocument.batch_id==args.batch_id,SourceDocument.source_uuid==args.uuid)).all()
 fs=db.scalars(select(DocumentFragment).where(DocumentFragment.document_id.in_([d.id for d in docs])).order_by(DocumentFragment.id)).all()
 from app.extraction.structured import try_structured
 import traceback
 try:
  direct=try_structured(fs,docs)
  print('FAST_RESULT',bool(direct))
 except Exception:traceback.print_exc()
 name=next((f.text.split(' | ',1)[1] for f in fs if f.text.startswith('采购项目名称 | ')),'')
 r=Extraction(project_name=name,packages=[PackageData(key='1',evidence_ids=[fs[0].id])])
 issues=reconcile_primary_tables(r,fs)
 print(json.dumps({'issues':issues,'recovered':r.model_dump()},ensure_ascii=False))
 r,issues=validate_extraction(r,fs)
 print(json.dumps({'validation_issues':issues,'validated':r.model_dump()},ensure_ascii=False))
 print(json.dumps({'currency_headings':[(f.id,f.text) for f,m in primary_rows(fs) if '金额' in f.text and len(f.text)<160]},ensure_ascii=False))
