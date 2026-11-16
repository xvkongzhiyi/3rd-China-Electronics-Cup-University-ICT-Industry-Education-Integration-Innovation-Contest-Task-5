"""Read source tables and development predictions; never selects evaluation labels."""
import json
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import SourceDocument,DocumentFragment
from app.extraction.quote_reconciler import native_rows

with SessionLocal() as db:
 for uid in ['t20260603_26681728','t20260706_26881757','t20260804_27071783']:
  ds=db.scalars(select(SourceDocument).where(SourceDocument.batch_id==8,SourceDocument.source_uuid==uid)).all()
  fs=db.scalars(select(DocumentFragment).where(DocumentFragment.document_id.in_([d.id for d in ds]))).all()
  print(uid)
  for f in fs:
   if '单层布帘' in f.text or '布线施工' in f.text or '399' in f.text or '企业会计' in f.text:
    print(json.dumps({'id':f.id,'doc':f.document_id,'page':f.page_no,'text':f.text,'metadata':f.bbox_json},ensure_ascii=False))
  for f,m,row in native_rows(fs):
   if '企业会计' in row['name']:print(json.dumps({'native':row,'metadata':m},ensure_ascii=False))
