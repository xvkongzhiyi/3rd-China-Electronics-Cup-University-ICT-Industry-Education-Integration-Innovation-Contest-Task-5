"""Repair all final item pointers from the same notice's literal source rows.

No extracted business fields, model outputs, reference answers or original files
are modified. Historical databases remain intact; use only an isolated candidate.
"""
import argparse,json
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.database import build_engine
from app.models import SourceDocument,DocumentFragment,Project,ProcurementPackage,LineItem
from app.services.evidence_selection import evidence_index,select_evidence
from app.extraction.normalizer import normalized_text

p=argparse.ArgumentParser();p.add_argument('--database',type=Path,required=True);p.add_argument('--batch-id',type=int,required=True);a=p.parse_args()
root=Path(__file__).resolve().parents[1];database=a.database.resolve();assert root/'artifacts' in database.parents
out=database.parent;assert (out/'refinement-report.json').exists()
stats={'notices':0,'items':0,'changed':0,'literal_pointer_after':0,'nonliteral_or_visual_retained':0};changes=[]
with Session(build_engine('sqlite:///'+str(database))) as db:
 for project in db.scalars(select(Project).where(Project.batch_id==a.batch_id)):
  ids=list(db.scalars(select(SourceDocument.id).where(SourceDocument.batch_id==a.batch_id,SourceDocument.source_uuid==project.source_uuid)))
  fs=db.scalars(select(DocumentFragment).where(DocumentFragment.document_id.in_(ids))).all();index=evidence_index(fs)
  items=db.scalars(select(LineItem).join(ProcurementPackage).where(ProcurementPackage.project_id==project.id)).all();stats['notices']+=1
  for item in items:
   stats['items']+=1;needle=normalized_text(item.raw_name)
   if item.evidence_id in index and needle in index[item.evidence_id][0]:stats['literal_pointer_after']+=1;continue
   candidates=[fid for fid,(text,m,header) in index.items() if needle and needle in text and not header]
   if not candidates:stats['nonliteral_or_visual_retained']+=1;continue
   selected=select_evidence(item.raw_name,candidates,index,[item.model_raw,item.brand_raw,item.quantity_raw])
   changes.append({'item_id':item.id,'uuid':project.source_uuid,'previous_evidence_id':item.evidence_id,'evidence_id':selected})
   item.evidence_id=selected;stats['changed']+=1;stats['literal_pointer_after']+=1
  db.commit()
report={'kind':'same-notice literal source pointer repair','statistics':stats,'changes':changes,'business_fields_changed':False,'reference_answers_used':False,'model_calls':0}
(out/'evidence-pointer-repair.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(stats))
