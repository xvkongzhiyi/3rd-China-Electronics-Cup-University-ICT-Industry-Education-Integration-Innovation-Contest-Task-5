"""Bounded, non-sensitive progress samples and a final batch performance report."""

from __future__ import annotations

import json
import logging
import shutil
import threading
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select

from app.models import AnnouncementResult, ExtractionRun, IngestionJob, ReviewIssue, SourceDocument
from app.parsers.registry import atomic_json

log = logging.getLogger("ict.telemetry")


def _time(value):
    if value is None:
        return None
    return value.isoformat() + ("Z" if value.tzinfo is None else "")


def _percentile(values, fraction):
    if not values:
        return None
    values = sorted(values)
    import math
    return values[max(0, math.ceil(len(values) * fraction) - 1)]


def _metrics(value):
    try:
        parsed = json.loads(value or "{}")
        return parsed if isinstance(parsed, dict) else {}
    except (TypeError, ValueError):
        return {}


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _cgroup_resources():
    """Read container-wide counters, including parser and PDF OCR child processes."""
    root = Path("/sys/fs/cgroup")
    output = {}
    try:
        values = dict(line.split(None, 1) for line in (root / "cpu.stat").read_text().splitlines())
        output["container_cpu_seconds"] = round(int(values["usage_usec"]) / 1_000_000, 3)
    except (OSError, KeyError, ValueError):
        pass
    for name, key in (("memory.current", "container_memory_bytes"),
                      ("memory.peak", "container_memory_peak_bytes")):
        try: output[key] = int((root / name).read_text().strip())
        except (OSError, ValueError): pass
    return output


def batch_performance(db, batch_id, job_id):
    """Read persisted facts once at the end; never copy document text into reports."""
    job = db.get(IngestionJob, job_id)
    if job is None or job.batch_id != batch_id:
        raise ValueError("BATCH_JOB_NOT_FOUND")
    documents = db.scalars(select(SourceDocument).where(SourceDocument.batch_id == batch_id)).all()
    runs = db.scalars(select(ExtractionRun).join(SourceDocument).where(SourceDocument.batch_id == batch_id)).all()
    announcements = db.scalars(select(AnnouncementResult).where(AnnouncementResult.batch_id == batch_id)).all()
    issues = db.scalars(select(ReviewIssue).where(ReviewIssue.batch_id == batch_id)).all()
    parse = [r for r in runs if r.stage == "parse"]
    extract = [r for r in runs if r.stage == "extract"]
    parsed = [_metrics(r.metrics_json) for r in parse]
    extracted = [_metrics(r.metrics_json) for r in extract]
    page_timings = [p for m in parsed for p in m.get("ocr_page_timings", []) if isinstance(p, dict)]
    provider_calls = Counter()
    api_calls = Counter()
    for m in parsed:
        calls = _number(m.get("ocr_api_calls"))
        if calls:
            provider_calls[m.get("ocr_provider") or "not_recorded"] += calls
            api_calls[m.get("ocr_api") or "not_recorded"] += calls
    usage = Counter()
    for m in extracted:
        for key, value in (m.get("usage") or {}).items():
            if key in {"prompt_tokens", "completion_tokens", "total_tokens",
                       "prompt_cache_hit_tokens", "prompt_cache_miss_tokens"}:
                usage[key] += _number(value)
    ocr_calls = sum(_number(m.get("ocr_api_calls")) for m in parsed)
    started = job.started_at
    finished = job.finished_at
    if started and finished:
        if started.tzinfo is None: started = started.replace(tzinfo=timezone.utc)
        if finished.tzinfo is None: finished = finished.replace(tzinfo=timezone.utc)
        elapsed = round((finished - started).total_seconds(), 3)
    else:
        elapsed = None
    return {
        "schema_version": 1,
        "batch_id": batch_id,
        "job": {"id": job_id, "status": job.status, "total": job.total,
                "processed": job.processed, "failed": job.failed,
                "import_completed_at": _time(job.import_completed_at),
                "started_at": _time(job.started_at), "finished_at": _time(job.finished_at),
                "server_processing_seconds": elapsed},
        "documents": {"count": len(documents), "bytes": sum(d.size or 0 for d in documents),
                      "types": dict(Counter(d.kind for d in documents)),
                      "parse_status": dict(Counter(d.parse_status for d in documents)),
                      "failed": [{"id": d.id, "source_uuid": d.source_uuid, "kind": d.kind}
                                 for d in documents if d.parse_status == "failed"]},
        "parse": {"runs": len(parse), "failed": sum(r.status == "failed" for r in parse),
                  "cache_hits": sum(bool(r.cache_hit) for r in parse),
                  "duration_sum_ms": sum(r.duration_ms or 0 for r in parse),
                  "duration_p95_ms": _percentile([r.duration_ms or 0 for r in parse], .95),
                  "by_type": dict(Counter(r.parser or "unknown" for r in parse))},
        "ocr": {"api_calls_recorded": ocr_calls,
                "pages_recorded": sum(_number(m.get("ocr_pages")) for m in parsed),
                "api_calls_by_name": dict(api_calls),
                "api_calls_by_provider": dict(provider_calls),
                "inference_sum_ms": sum(_number(p.get("inference_ms")) for p in page_timings)
                    + sum(_number(m.get("ocr_inference_ms")) for m in parsed if not m.get("ocr_page_timings")),
                "prepare_sum_ms": sum(_number(p.get("prepare_ms")) for p in page_timings)
                    + sum(_number(m.get("ocr_prepare_ms")) for m in parsed if not m.get("ocr_page_timings")),
                "timed_pdf_pages": len(page_timings),
                "pdf_page_p95_ms": _percentile([_number(p.get("total_ms")) for p in page_timings], .95),
                "pdf_page_max_ms": max((_number(p.get("total_ms")) for p in page_timings), default=None)},
        "model": {"runs": len(extract), "cache_hits": sum(bool(r.cache_hit) for r in extract),
                  "attempts_recorded": sum(_number(m.get("attempts")) for m in extracted if not m.get("cache_hit")),
                  "duration_sum_ms": sum(r.duration_ms or 0 for r in extract),
                  "duration_p95_ms": _percentile([r.duration_ms or 0 for r in extract], .95),
                  "models": dict(Counter(r.model or "unknown" for r in extract)),
                  "tokens": dict(usage)},
        "announcements": {"completed": sum(r.status == "completed" for r in announcements),
                          "failed": sum(r.status == "failed" for r in announcements),
                          "duration_p50_ms": _percentile([r.duration_ms or 0 for r in announcements], .5),
                          "duration_p95_ms": _percentile([r.duration_ms or 0 for r in announcements], .95),
                          "slowest": [{"source_uuid": r.source_uuid, "duration_ms": r.duration_ms,
                                       "status": r.status} for r in sorted(announcements,
                                       key=lambda r: r.duration_ms or 0, reverse=True)[:10]],
                          "failure_codes": dict(Counter(r.error_code for r in announcements if r.error_code))},
        "review_issue_codes": dict(Counter(i.code for i in issues)),
        "interpretation": "Recorded calls and tokens are application metrics, not provider billing or official accuracy; prefetch may issue calls not reflected in persisted parse runs.",
    }


class JobTelemetry:
    def __init__(self, factory, settings, batch_id, job_id):
        self.factory = factory
        self.batch_id = batch_id
        self.job_id = job_id
        self.interval = settings.batch_telemetry_interval_seconds
        self.directory = settings.cache_dir / str(batch_id)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "telemetry.jsonl"
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._loop, name="batch-telemetry", daemon=True)
        self.settings = {"ocr_provider": settings.ocr_provider,
                         "model_name": settings.model_name,
                         "model_max_concurrency": settings.model_max_concurrency,
                         "parser_workers": settings.parser_workers,
                         "parser_prefetch_workers": settings.parser_prefetch_workers,
                         "pdf_ocr_workers": settings.pdf_ocr_workers,
                         "pdf_ocr_global_workers": settings.pdf_ocr_global_workers,
                         "pdf_ocr_parallel_min_pages": settings.pdf_ocr_parallel_min_pages,
                         "ocr_fallback_local": settings.ocr_fallback_local}

    def _append(self, value):
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(value, ensure_ascii=False) + "\n")

    def _snapshot(self):
        with self.factory() as db:
            job = db.get(IngestionJob, self.job_id)
            if job is None: return
            statuses = db.execute(select(SourceDocument.parse_status, func.count())
                .where(SourceDocument.batch_id == self.batch_id)
                .group_by(SourceDocument.parse_status)).all()
            stages = db.execute(select(ExtractionRun.stage, ExtractionRun.status, func.count())
                .join(SourceDocument).where(SourceDocument.batch_id == self.batch_id)
                .group_by(ExtractionRun.stage, ExtractionRun.status)).all()
            disk = shutil.disk_usage(self.directory)
            self._append({"at": datetime.now(timezone.utc).isoformat(),
                          "kind": "progress", "batch_id": self.batch_id,
                          "job_id": self.job_id, "status": job.status, "stage": job.current_stage,
                          "total": job.total, "processed": job.processed, "failed": job.failed,
                          "documents_by_status": {status: count for status, count in statuses},
                          "runs_by_stage_status": {f"{stage}:{status}": count for stage, status, count in stages},
                          "worker_process_cpu_seconds": round(time.process_time(), 3),
                          "cache_volume_free_bytes": disk.free,
                          **_cgroup_resources()})

    def _loop(self):
        while not self.stop_event.is_set():
            try: self._snapshot()
            except Exception as exc: log.warning("telemetry_sample_failed job=%s type=%s", self.job_id, type(exc).__name__)
            self.stop_event.wait(self.interval)

    def start(self):
        self._append({"at": datetime.now(timezone.utc).isoformat(), "kind": "config",
                      "batch_id": self.batch_id, "job_id": self.job_id, **self.settings})
        self.thread.start()

    def close(self):
        self.stop_event.set()
        self.thread.join(timeout=15)
        self._snapshot()
        with self.factory() as db:
            summary = batch_performance(db, self.batch_id, self.job_id)
        summary["configuration"] = self.settings
        samples = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try: item = json.loads(line)
            except ValueError: continue
            if item.get("kind") == "progress": samples.append(item)
        summary["resource_samples"] = {
            "count": len(samples),
            "sampled_container_memory_max_bytes": max(
                (_number(item.get("container_memory_bytes")) for item in samples), default=None),
            "container_lifetime_memory_peak_bytes": max(
                (_number(item.get("container_memory_peak_bytes")) for item in samples), default=None),
            "minimum_cache_free_bytes": min(
                (_number(item.get("cache_volume_free_bytes")) for item in samples), default=None),
            "last_container_cpu_seconds": samples[-1].get("container_cpu_seconds") if samples else None,
        }
        for name in ("pipeline-profile.json", "prefetch-report.json"):
            path = self.directory / name
            if path.is_file():
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if name == "pipeline-profile.json":
                        summary["pipeline_concurrency"] = {key: data.get(key) for key in
                            ("model_limit", "max_active_model", "mean_active_model", "fraction_at_model_limit")}
                    else:
                        summary["prefetch"] = {key: data.get(key) for key in
                            ("workers", "submitted", "completed", "cache_hits", "errors", "error_type")}
                except (OSError, ValueError):
                    log.warning("telemetry_auxiliary_read_failed job=%s file=%s", self.job_id, name)
        atomic_json(self.directory / "telemetry-summary.json", summary)
