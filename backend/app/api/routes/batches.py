import shutil
import asyncio
from uuid import uuid4
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models import DatasetBatch, IngestionJob, SourceDocument, utcnow
from app.schemas import BatchRead, BatchUploadResponse
from app.services.archives import inspect_outer_archive, store_upload, validate_archive_pair

router = APIRouter(prefix="/batches", tags=["batches"])


class BatchVisibility(BaseModel):
    hidden: bool


@router.get('/{batch_id}/progress')
def batch_progress(batch_id:int,db:Session=Depends(get_db)):
    job=db.scalar(select(IngestionJob).where(IngestionJob.batch_id==batch_id).order_by(IngestionJob.id.desc()).limit(1))
    if job is None:raise HTTPException(404,'批次任务不存在')
    return {k:getattr(job,k) for k in ('id','batch_id','status','total','processed','failed','current_stage','started_at','finished_at')}


@router.post("", response_model=BatchUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_batch(
    name: str = Form(min_length=1, max_length=200),
    batch_type: str = Form(default="user", pattern="^(baseline|evaluation|user)$"),
    html_zip: UploadFile = File(),
    attachment_zip: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    # Network upload must not hold SQLite's writer lock for several gigabytes.
    staging_dir = settings.upload_dir.resolve() / ".staging" / uuid4().hex
    batch_dir = staging_dir
    html_stored = None
    attachment_stored = None
    try:
        html_stored = await store_upload(html_zip, batch_dir / "html.zip")
        if attachment_zip is not None:
            attachment_stored = await store_upload(attachment_zip, batch_dir / "attachments.zip")
        # Begin the processing clock after both inputs are durably copied, before
        # archive inspection or queueing. Worker started_at excludes these phases.
        import_completed_at = utcnow()
        html_info = await asyncio.to_thread(inspect_outer_archive, html_stored.path, kind="html")
        attachment_info = None
        if attachment_stored is not None:
            attachment_info = await asyncio.to_thread(inspect_outer_archive, attachment_stored.path, kind="attachment")
        validate_archive_pair(html_info, attachment_info)

        batch = DatasetBatch(name=name, batch_type=batch_type, status="created")
        db.add(batch)
        db.flush()
        batch_dir = settings.upload_dir.resolve() / str(batch.id)
        staging_dir.rename(batch_dir)

        db.add(
            SourceDocument(
                batch_id=batch.id,
                kind="html_archive",
                filename=html_zip.filename or "html.zip",
                sha256=html_stored.sha256,
                size=html_stored.size,
            )
        )
        if attachment_stored is not None:
            db.add(
                SourceDocument(
                    batch_id=batch.id,
                    kind="attachment_archive",
                    filename=attachment_zip.filename or "attachments.zip",
                    sha256=attachment_stored.sha256,
                    size=attachment_stored.size,
                )
            )
        job = IngestionJob(batch_id=batch.id, status="queued", total=len(html_info.source_ids), import_completed_at=import_completed_at)
        db.add(job)
        batch.status = "queued"
        db.commit()
        db.refresh(batch)
        db.refresh(job)
        attachment_count = len(attachment_info.source_ids) if attachment_info else 0
        return {
            "batch_id": batch.id,
            "job_id": job.id,
            "status": batch.status,
            "html_count": len(html_info.source_ids),
            "attachment_count": attachment_count,
            "missing_attachment_count": len(html_info.source_ids) - attachment_count,
        }
    except Exception:
        db.rollback()
        upload_root = settings.upload_dir.resolve()
        resolved_batch_dir = batch_dir.resolve()
        if upload_root in resolved_batch_dir.parents and resolved_batch_dir.exists():
            shutil.rmtree(resolved_batch_dir)
        if staging_dir.exists() and upload_root in staging_dir.resolve().parents:
            shutil.rmtree(staging_dir)
        raise


@router.get("", response_model=list[BatchRead])
def list_batches(include_hidden: bool = False, db: Session = Depends(get_db)):
    query = select(DatasetBatch)
    if not include_hidden:
        query = query.where(DatasetBatch.is_hidden.is_(False))
    return db.scalars(query.order_by(DatasetBatch.created_at.desc())).all()


@router.patch("/{batch_id}/visibility", response_model=BatchRead)
def set_batch_visibility(batch_id: int, payload: BatchVisibility, db: Session = Depends(get_db)):
    batch = db.get(DatasetBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="批次不存在")
    if payload.hidden and batch.is_active:
        raise HTTPException(status_code=409, detail="请先切换当前批次，再隐藏此批次")
    if payload.hidden and batch.status in {"queued", "processing"}:
        raise HTTPException(status_code=409, detail="处理中的批次不能隐藏")
    batch.is_hidden = payload.hidden
    db.commit()
    db.refresh(batch)
    return batch


@router.post("/{batch_id}/activate", response_model=BatchRead)
def activate_batch(batch_id: int, db: Session = Depends(get_db)):
    batch = db.get(DatasetBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="批次不存在")
    if batch.is_hidden:
        raise HTTPException(status_code=409, detail="请先恢复该批次，再设为当前")
    db.execute(update(DatasetBatch).values(is_active=False))
    batch.is_active = True
    db.commit()
    db.refresh(batch)
    return batch

