"""Inspect source-table scope decisions in an explicitly selected database."""
import argparse,json
from sqlalchemy import select
from app.core.database import build_engine
from sqlalchemy.orm import Session
from app.models import SourceDocument,DocumentFragment
from app.extraction.table_reconciler import primary_rows,item_row,reconcile_primary_tables
from app.extraction.contracts import Extraction,PackageData
p=argparse.ArgumentParser();p.add_argument('--database',required=True);p.add_argument('--batch-id',type=int,required=True);p.add_argument('--uuid',required=True);a=p.parse_args()
with Session(build_engine('sqlite:///'+a.database)) as db:
 ds=db.scalars(select(SourceDocument).where(SourceDocument.batch_id==a.batch_id,SourceDocument.source_uuid==a.uuid)).all()
 fs=db.scalars(select(DocumentFragment).where(DocumentFragment.document_id.in_([d.id for d in ds])).order_by(DocumentFragment.id)).all()
 for f,m in primary_rows(fs):
  if '金额' in f.text or '明细报价' in f.text or item_row(m):print(json.dumps({'id':f.id,'text':f.text,'section':m['section'],'row':f.row_no,'header':m['header_row'],'is_item':bool(item_row(m))},ensure_ascii=False))
 r=Extraction(project_name='debug',packages=[PackageData(key='教学仪器')]);print(reconcile_primary_tables(r,fs));print(r.model_dump_json())
