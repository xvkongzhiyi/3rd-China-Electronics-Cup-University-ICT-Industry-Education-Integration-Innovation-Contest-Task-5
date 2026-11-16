import json
from collections import Counter
from statistics import mean

from sqlalchemy import func, select

from app.models import (AnnouncementResult, DocumentFragment, ExtractionRun, LineItem,
                        ProcurementPackage, Project, ReviewIssue, SourceDocument)


def percentile(values, q=.95):
    if not values: return None
    return sorted(values)[min(len(values)-1, max(0, __import__('math').ceil(len(values)*q)-1))]


def batch_quality(db, batch_id):
    docs = db.scalars(select(SourceDocument).where(SourceDocument.batch_id == batch_id)).all()
    ids = [d.id for d in docs]
    runs = db.scalars(select(ExtractionRun).where(ExtractionRun.document_id.in_(ids))).all()
    results = db.scalars(select(AnnouncementResult).where(AnnouncementResult.batch_id == batch_id)).all()
    issues = db.scalars(select(ReviewIssue).where(ReviewIssue.batch_id == batch_id)).all()
    items = db.scalars(select(LineItem).join(ProcurementPackage).join(Project).where(Project.batch_id == batch_id)).all()
    parse_metrics = [json.loads(r.metrics_json or "{}") for r in runs if r.stage == "parse"]
    extraction = [json.loads(r.metrics_json or "{}") for r in runs if r.stage == "extract"]
    times = [r.duration_ms for r in results]
    return {"batch_id": batch_id, "announcements": dict(Counter(r.status for r in results)),
        "sources": dict(Counter(d.kind for d in docs)), "parse_status": dict(Counter(d.parse_status for d in docs)),
        "projects": db.scalar(select(func.count()).select_from(Project).where(Project.batch_id == batch_id)),
        "line_items": len(items), "actual_items": sum(i.record_type == "actual_award" for i in items),
        "field_missing": {f: sum(getattr(i, f) is None for i in items) for f in ["raw_name", "category", "brand_raw", "model_raw", "quantity_raw", "unit_price_fen", "total_price_fen"]},
        "review_issues": dict(Counter(i.code for i in issues)),
        "ocr_pages": sum(m.get("ocr_pages", 0) for m in parse_metrics),
        "model_calls": sum(m.get("attempts", 1) for m in extraction if not m.get("cache_hit")),
        "vision_images": sum(m.get('vision_images',0) for m in extraction),
        "cache_hits": sum(r.cache_hit for r in runs),
        "models": list({(m.get("model"),m.get("reasoning_effort"),m.get("version")) for m in extraction if m.get('provider')!='rules'}),
        "structured_notices":sum(m.get('provider')=='rules' for m in extraction),
        "competition_model_compliant": all(m.get("competition_compliant", False) for m in extraction) if extraction else False,
        "processing_ms": {"mean": round(mean(times), 2) if times else None, "p95": percentile(times)},
        "results": [{"uuid": r.source_uuid, "status": r.status, "duration_ms": r.duration_ms, "error_code": r.error_code} for r in results],
        "accuracy": None, "accuracy_note": "运行成功率不等于准确率；尚无完整人工金标准，不报告虚构精确率/召回率。"}
