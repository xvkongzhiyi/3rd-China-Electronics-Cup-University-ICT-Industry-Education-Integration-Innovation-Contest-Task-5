"""SQLite queue worker. One writer; bounded concurrent model requests."""
import argparse
import os
import json
import logging
import signal
import threading
import time
import uuid as uuid_module
import zipfile
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, ProcessPoolExecutor,Future, wait
from multiprocessing import get_context
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, text, update, or_

from app.core.config import get_settings
from app.core.database import SessionLocal, init_database
from app.extraction.llm_client import LLMClient
from app.models import (AnnouncementResult, DatasetBatch, ExtractionRun, IngestionJob,
                        Project, SourceDocument, utcnow)
from app.services.ingestion import (issue, persist_extraction, prepare_announcement, source_entries,snapshot_fragments)
from app.services.prefetch import ParserPrefetch
from app.services.pipeline_profile import PipelineProfile
from app.services.job_telemetry import JobTelemetry

log = logging.getLogger("ict.worker")
STOP = threading.Event()


def initialize_parser_process(pdf_ocr_slots=None):
    # Each parser already runs in its own process. Avoid nested BLAS pools.
    for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
        os.environ[name]='1'
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    from app.parsers.pdf import configure_pdf_ocr_limiter
    configure_pdf_ocr_limiter(pdf_ocr_slots)


def claim_job(factory=SessionLocal, settings=None):
    settings = settings or get_settings()
    with factory() as db:
        # SQLite serializes this short claim transaction across worker processes.
        db.execute(text("BEGIN IMMEDIATE"))
        stale = utcnow() - timedelta(seconds=settings.worker_lease_seconds)
        db.execute(update(IngestionJob).where(IngestionJob.status == "processing",
            or_(IngestionJob.heartbeat_at < stale, IngestionJob.heartbeat_at.is_(None))).values(status="queued", worker_token=None, current_stage="recovering"))
        if db.scalar(select(IngestionJob.id).where(IngestionJob.status == "processing").limit(1)):
            db.commit(); return None
        job = db.scalar(select(IngestionJob).where(IngestionJob.status == "queued").order_by(IngestionJob.id).limit(1))
        if job is None: db.commit(); return None
        job.status = "processing"; job.worker_token = uuid_module.uuid4().hex
        job.heartbeat_at = utcnow(); job.started_at = job.started_at or utcnow(); job.current_stage = "parsing"
        batch = db.get(DatasetBatch, job.batch_id); batch.status = "processing"
        db.commit()
        return job.id, job.worker_token


def _heartbeat(factory, job_id, token, done):
    while not done.wait(10):
        try:
            with factory() as db:
                db.execute(update(IngestionJob).where(IngestionJob.id == job_id,
                    IngestionJob.worker_token == token).values(heartbeat_at=utcnow()))
                db.commit()
        except Exception:
            log.warning("heartbeat_retry job=%s", job_id)


def run_job(job_id, token=None, factory=SessionLocal, settings=None, client=None):
    s = settings or get_settings(); own_client=client is None; client = client or LLMClient(s)
    done = threading.Event()
    thread = threading.Thread(target=_heartbeat, args=(factory, job_id, token, done), daemon=True)
    thread.start()
    prefetch=None
    profile=None
    telemetry=None
    try:
        with factory() as db:
            job = db.get(IngestionJob, job_id); batch_id = job.batch_id
            if s.pipeline_profile_enabled:
                profile = PipelineProfile(s.cache_dir, batch_id, s.model_max_concurrency)
            if s.batch_telemetry_enabled:
                try:
                    telemetry = JobTelemetry(factory, s, batch_id, job_id)
                    telemetry.start()
                except Exception as exc:
                    telemetry = None
                    log.warning("telemetry_start_failed job=%s type=%s", job_id, type(exc).__name__)
            if not s.model_is_declared:
                raise RuntimeError("MODEL_NOT_CONFIGURED")
            root = s.upload_dir / str(batch_id)
            entries = source_entries(root / "html.zip", ".html")
            attachment_entries = source_entries(root / "attachments.zip", ".zip") if (root / "attachments.zip").exists() else {}
            checkpoints = {r.source_uuid: r for r in db.scalars(select(AnnouncementResult).where(AnnouncementResult.batch_id == batch_id))}
            job.total = len(entries); job.processed = len(checkpoints)
            job.failed = sum(r.status == "failed" for r in checkpoints.values()); db.commit()
            prefetch=ParserPrefetch(root/'attachments.zip',s,batch_id,checkpoints);prefetch.start()
            tasks = iter((uid, name) for uid, name in sorted(entries.items()) if uid not in checkpoints)
            futures = {}

            def finish_failed(uid, code, elapsed=0):
                db.rollback()
                issue(db, batch_id, uid, code.split(":")[0], code)
                db.add(AnnouncementResult(batch_id=batch_id, source_uuid=uid, status="failed", duration_ms=elapsed, error_code=code[:64]))
                job = db.get(IngestionJob, job_id); job.processed += 1; job.failed += 1
                db.commit(); log.warning("announcement_failed batch=%s uuid=%s code=%s", batch_id, uid, code)

            def finish_ready(timeout=0):
                if not futures:return
                completed, _ = wait(tuple(futures), timeout=timeout, return_when=FIRST_COMPLETED)
                for future in completed:
                    uid, fragments, doc_id, started, is_model = futures.pop(future)
                    if profile and is_model: profile.record("model_done")
                    elapsed = round((time.perf_counter() - started) * 1000)
                    try:
                        result, metrics = future.result()
                        job = db.get(IngestionJob, job_id); job.current_stage = "validating"; db.commit()
                        if profile: profile.record("persist_start")
                        persist_extraction(db, batch_id, uid, result, fragments, doc_id, metrics)
                        if profile: profile.record("persist_done")
                        row = db.scalar(select(AnnouncementResult).where(AnnouncementResult.batch_id == batch_id, AnnouncementResult.source_uuid == uid))
                        row.duration_ms = elapsed
                        job = db.get(IngestionJob, job_id); job.processed += 1; db.commit()
                        log.info("announcement_completed %s", json.dumps({"batch_id": batch_id,"uuid":uid,**metrics}))
                    except Exception as exc:
                        code = str(exc)[:100] if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__
                        finish_failed(uid, code, elapsed)

            process_context=get_context('spawn')
            pdf_ocr_slots=process_context.BoundedSemaphore(s.pdf_ocr_global_workers)
            with zipfile.ZipFile(root / "html.zip") as html_zip, ThreadPoolExecutor(max_workers=s.model_max_concurrency) as executor, ProcessPoolExecutor(max_workers=max(1,s.parser_workers),mp_context=process_context,initializer=initialize_parser_process,initargs=(pdf_ocr_slots,)) as parse_pool:
                attachment_zip = zipfile.ZipFile(root / "attachments.zip") if attachment_entries else None
                exhausted = False
                try:
                    while futures or not exhausted:
                        while not exhausted and not STOP.is_set() and len(futures) < s.model_max_concurrency:
                            try: uid, name = next(tasks)
                            except StopIteration: exhausted = True; break
                            started = time.perf_counter()
                            try:
                                if profile: profile.record("prepare_start")
                                job = db.get(IngestionJob, job_id); job.current_stage = "parsing"; db.commit()
                                attachment = attachment_zip.read(attachment_entries[uid]) if uid in attachment_entries else None
                                candidate, fragments, doc_id = prepare_announcement(db, s, batch_id, uid, html_zip.read(name), attachment,
                                    parse_pool=parse_pool,on_wait=finish_ready)
                                if profile: profile.record("prepare_done")
                                fragments=snapshot_fragments(fragments)
                                job.current_stage = "extracting"; db.commit()
                                structured=None
                                if s.structured_fast_path:
                                    from app.extraction.structured import try_structured
                                    documents=db.scalars(select(SourceDocument).where(SourceDocument.batch_id==batch_id,SourceDocument.source_uuid==uid)).all()
                                    structured=try_structured(fragments,documents)
                                if structured is None:
                                    future = executor.submit(client.extract, candidate, batch_id, fragments)
                                    if profile: profile.record("model_submit")
                                else:
                                    future=Future();future.set_result(structured)
                                futures[future] = (uid, fragments, doc_id, started, structured is None)
                            except Exception as exc:
                                if profile: profile.record("prepare_error")
                                finish_failed(uid, type(exc).__name__ + ":" + str(exc)[:80] if isinstance(exc, ValueError) else type(exc).__name__)
                        if STOP.is_set(): exhausted = True
                        if not futures: continue
                        finish_ready(1)
                finally:
                    if attachment_zip: attachment_zip.close()
            prefetch.close();prefetch=None
            job = db.get(IngestionJob, job_id); job.heartbeat_at = utcnow()
            if STOP.is_set() and job.processed < job.total:
                job.status = "queued"; job.current_stage = "paused_for_restart"
            else:
                job.status = "failed" if job.failed == job.total else "completed"
                job.current_stage = "completed"; job.finished_at = utcnow()
            db.get(DatasetBatch, batch_id).status = job.status
            # Flush facts and checkpoints before exposing terminal status.
            db.commit()
    except Exception as exc:
        with factory() as db:
            job = db.get(IngestionJob, job_id); job.status = "failed"
            job.error = str(exc) if str(exc) == "MODEL_NOT_CONFIGURED" else "WORKER_FAILED:" + type(exc).__name__
            job.finished_at = utcnow(); job.current_stage = "failed"
            db.get(DatasetBatch, job.batch_id).status = "failed"; db.commit()
        log.exception("job_failed id=%s", job_id)
    finally:
        if prefetch:prefetch.close()
        if profile:
            try: profile.close()
            except Exception: log.warning("pipeline_profile_write_failed job=%s", job_id)
        if telemetry:
            try: telemetry.close()
            except Exception: log.exception("telemetry_final_write_failed job=%s", job_id)
        done.set(); thread.join(timeout=1)
        if own_client:client.close()


def main():
    p = argparse.ArgumentParser(); p.add_argument("--once", action="store_true"); args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for sig in (signal.SIGTERM, signal.SIGINT): signal.signal(sig, lambda *_: STOP.set())
    init_database()
    while not STOP.is_set():
        job = claim_job()
        if job: run_job(*job)
        if args.once: break
        if not job: STOP.wait(2)


if __name__ == "__main__": main()
