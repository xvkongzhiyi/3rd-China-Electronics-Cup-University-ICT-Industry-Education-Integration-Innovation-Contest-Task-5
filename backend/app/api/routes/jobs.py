from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import IngestionJob
from datetime import timezone

router = APIRouter(prefix="/jobs", tags=["jobs"])


def utc_iso(value):
    if value is None: return None
    return value.replace(tzinfo=value.tzinfo or timezone.utc).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


@router.get("/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(IngestionJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return {
        "id": job.id,
        "batch_id": job.batch_id,
        "status": job.status,
        "total": job.total,
        "processed": job.processed,
        "failed": job.failed,
        "error": job.error,
        "import_completed_at": utc_iso(job.import_completed_at),
        "started_at": utc_iso(job.started_at),
        "finished_at": utc_iso(job.finished_at),
        "current_stage": job.current_stage,
    }

