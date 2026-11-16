"""Reprocess only project-owned OCR integration failures after a parser repair."""
import json
import argparse
from sqlalchemy import delete, select
from app.core.database import SessionLocal
from app.models import (AnnouncementResult, DatasetBatch, IngestionJob, Project, ReviewIssue, SourceDocument)

p=argparse.ArgumentParser();p.add_argument('--refresh-scan',action='store_true');args=p.parse_args()

with SessionLocal() as db:
    batch_id=2
    job=db.scalar(select(IngestionJob).where(IngestionJob.batch_id==batch_id))
    if job.status not in {'completed','failed'}:raise SystemExit('Wait for current job to finish before repair')
    if db.get(DatasetBatch,batch_id).name!='official-dev':raise SystemExit('This repair is restricted to the development benchmark')
    issues=db.scalars(select(ReviewIssue).where(ReviewIssue.batch_id==batch_id)).all()
    uuids={json.loads(i.detail)['source_uuid'] for i in issues if i.code=='PARSE_FAILED' and 'TypeError' in i.detail}
    uuids.update(db.scalars(select(AnnouncementResult.source_uuid).where(AnnouncementResult.batch_id==batch_id,
                                                                       AnnouncementResult.status=='failed')))
    if args.refresh_scan:uuids.add('t20260206_26155241')
    if not uuids:print('No OCR failures remain');raise SystemExit(0)
    # Existing successful announcements remain untouched; uploaded originals remain intact.
    db.execute(delete(Project).where(Project.batch_id==batch_id,Project.source_uuid.in_(uuids)))
    db.execute(delete(SourceDocument).where(SourceDocument.batch_id==batch_id,SourceDocument.source_uuid.in_(uuids)))
    db.execute(delete(AnnouncementResult).where(AnnouncementResult.batch_id==batch_id,AnnouncementResult.source_uuid.in_(uuids)))
    for i in issues:
        if json.loads(i.detail).get('source_uuid') in uuids:db.delete(i)
    job.status='queued';job.error=None;job.finished_at=None
    db.get(DatasetBatch,batch_id).status='queued';db.commit()
    print('Requeued OCR/schema-affected development announcements:',sorted(uuids))
