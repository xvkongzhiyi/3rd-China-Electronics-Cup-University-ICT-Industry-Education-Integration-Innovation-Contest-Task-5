from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import AnnouncementResult, DatasetBatch, IngestionJob
from app.services.export_xlsx import export_workbook
from app.services.quality import batch_quality

router = APIRouter(tags=["outputs"])


def require_batch(db, batch_id):
    if db.get(DatasetBatch, batch_id) is None: raise HTTPException(404, "批次不存在")


@router.get("/batches/{batch_id}/quality")
def quality(batch_id: int, db: Session = Depends(get_db)):
    require_batch(db, batch_id)
    return batch_quality(db, batch_id)


@router.get("/batches/{batch_id}/export.xlsx")
def export(batch_id: int, db: Session = Depends(get_db)):
    require_batch(db, batch_id)
    return Response(export_workbook(db, batch_id), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="batch-{batch_id}.xlsx"'})


@router.post("/jobs/{job_id}/retry")
def retry(job_id: int, db: Session = Depends(get_db)):
    job = db.get(IngestionJob, job_id)
    if job is None: raise HTTPException(404, "任务不存在")
    if job.status not in {"failed", "completed"}: raise HTTPException(409, "只可重试已结束任务")
    from sqlalchemy import delete
    db.execute(delete(AnnouncementResult).where(AnnouncementResult.batch_id == job.batch_id, AnnouncementResult.status == "failed"))
    job.status = "queued"; job.error = None; job.finished_at = None
    db.get(DatasetBatch, job.batch_id).status = "queued"; db.commit()
    return {"id": job_id, "batch_id": job.batch_id, "status": "queued"}


@router.get("/metrics/summary")
def metrics(batch_id: int, db: Session = Depends(get_db)):
    require_batch(db, batch_id)
    return batch_quality(db, batch_id)
