import json

from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.core.database import Base, build_engine
from app.models import (AnnouncementResult, DatasetBatch, ExtractionRun, IngestionJob,
                        ReviewIssue, SourceDocument, utcnow)
from app.services.job_telemetry import JobTelemetry, batch_performance


def test_full_batch_telemetry_records_progress_and_private_safe_summary(tmp_path):
    engine = build_engine("sqlite:///" + str(tmp_path / "test.db"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        db.add(DatasetBatch(id=1, name="full", status="completed"))
        db.flush()
        db.add(IngestionJob(id=1, batch_id=1, status="completed", total=1,
                            processed=1, failed=0, started_at=utcnow(), finished_at=utcnow()))
        db.add(SourceDocument(id=1, batch_id=1, source_uuid="notice-1", kind="pdf",
                              filename="notice-1.pdf", sha256="a" * 64, size=100,
                              parse_status="parsed"))
        db.flush()
        db.add(AnnouncementResult(batch_id=1, source_uuid="notice-1", status="completed",
                                  duration_ms=1200))
        db.add(ReviewIssue(batch_id=1, entity_type="announcement", code="TEST_WARNING", detail="{}"))
        db.add(ExtractionRun(document_id=1, stage="parse", parser="pdf", status="parsed",
                             duration_ms=800, cache_hit=False, metrics_json=json.dumps({
                                 "ocr_pages": 1, "ocr_api_calls": 1,
                                 "ocr_provider": "aliyun", "ocr_inference_ms": 500,
                                 "ocr_page_timings": [{"page": 1, "total_ms": 700,
                                                       "inference_ms": 500}]})))
        db.add(ExtractionRun(document_id=1, stage="extract", model="deepseek-flash",
                             status="completed", duration_ms=400, cache_hit=False,
                             metrics_json=json.dumps({"attempts": 1, "usage": {
                                 "prompt_tokens": 100, "completion_tokens": 20,
                                 "total_tokens": 120}})))
        db.commit()
    settings = Settings(cache_dir=tmp_path / "cache", ocr_provider="aliyun",
                        model_name="deepseek-flash", model_max_concurrency=8,
                        parser_workers=2, pdf_ocr_workers=4, parser_prefetch_workers=1)
    telemetry = JobTelemetry(factory, settings, 1, 1)
    telemetry.start()
    telemetry.close()
    output = settings.cache_dir / "1"
    lines = [json.loads(line) for line in (output / "telemetry.jsonl").read_text(encoding="utf-8").splitlines()]
    summary = json.loads((output / "telemetry-summary.json").read_text(encoding="utf-8"))
    assert lines[0]["kind"] == "config"
    assert any(line["kind"] == "progress" and line["processed"] == 1 for line in lines)
    assert summary["ocr"]["api_calls_recorded"] == 1
    assert summary["ocr"]["api_calls_by_provider"] == {"aliyun": 1}
    assert summary["ocr"]["inference_sum_ms"] == 500
    assert summary["ocr"]["pdf_page_p95_ms"] == 700
    assert summary["model"]["tokens"]["total_tokens"] == 120
    assert summary["review_issue_codes"] == {"TEST_WARNING": 1}
    assert summary["configuration"]["pdf_ocr_workers"] == 4
    assert summary["resource_samples"]["count"] >= 1
    assert "notice-1.pdf" not in json.dumps(summary)
    with factory() as db:
        assert batch_performance(db, 1, 1)["announcements"]["completed"] == 1
