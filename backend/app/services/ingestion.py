import hashlib
import json
import time
import zipfile
from concurrent.futures import wait
from itertools import chain
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import delete, select,insert

from app.extraction.candidate_locator import locate_candidates
from app.extraction.normalizer import money_fen, quantity
from app.extraction.validator import validate_extraction
from app.models import (AnnouncementResult, Award, BidParticipation, DocumentFragment,
    ExtractionRun, LineItem, Organization, OrganizationAlias, ProcurementPackage,
    ProductSupplier, Project, ReviewIssue, SourceDocument)
from app.parsers.archive import walk_archive
from app.parsers.registry import parse_document
from app.services.archives import _extract_source_id
from app.services.evidence_selection import evidence_index,select_evidence


def snapshot_fragments(fragments):
    """Copy eagerly on the DB owner thread; model threads must never lazy-load ORM."""
    fields=('id','document_id','text','page_no','dom_path','table_no','row_no','bbox_json')
    return [SimpleNamespace(**{key:getattr(f,key,None) for key in fields}) for f in fragments]


def issue(db, batch_id, uuid, code, detail=None):
    db.add(ReviewIssue(batch_id=batch_id, entity_type="announcement", code=code[:64],
                       detail=json.dumps({"source_uuid": uuid, "message": detail or code}, ensure_ascii=False)))


def source_entries(path: Path, suffix):
    with zipfile.ZipFile(path) as z:
        return {_extract_source_id(f.filename): f.filename for f in z.infolist()
                if not f.is_dir() and f.filename.lower().endswith(suffix) and _extract_source_id(f.filename)}


def wait_for_parse(future, on_wait=None):
    if on_wait is None:
        return future.result()
    while not future.done():
        wait((future,), timeout=.25)
        if not future.done():
            on_wait()
    return future.result()


def prepare_announcement(db, settings, batch_id, uuid, html_data, attachment_data=None, parse_pool=None, on_wait=None):
    # Each source is its own checkpoint. Resume an interrupted attachment set, and
    # run expensive parsers/OCR without holding SQLite's writer lock.
    docs = db.scalars(select(SourceDocument).where(SourceDocument.batch_id == batch_id,
                        SourceDocument.source_uuid == uuid)).all()
    existing = {d.filename: d for d in docs}
    db.commit()
    nested = ((leaf.name, leaf.data, leaf.kind) for leaf in walk_archive(attachment_data, settings)) if attachment_data else ()
    leaves = chain([(uuid + ".html", html_data, "html")], nested)
    pending=[]
    for index, (name, data, kind) in enumerate(leaves):
        safe_name = (uuid + "/" + str(index) + "/" + name)[-500:]
        doc = existing.get(safe_name)
        if doc is not None and doc.parse_status in {"parsed", "unsupported"}: continue
        if doc is None:
            doc = SourceDocument(batch_id=batch_id, source_uuid=uuid, kind=kind,
                filename=safe_name, sha256=hashlib.sha256(data).hexdigest(), size=len(data), parse_status="processing")
            db.add(doc)
        db.flush();db.commit()
        if parse_pool is not None:
            pending.append((doc,name,kind,time.perf_counter(),parse_pool.submit(parse_document,data,name,settings,batch_id)))
        else:
            from concurrent.futures import Future
            future=Future()
            try:future.set_result(parse_document(data,name,settings,batch_id))
            except Exception as exc:future.set_exception(exc)
            pending.append((doc,name,kind,time.perf_counter(),future))
    for doc,name,kind,started,future in pending:
        error=None
        try:parsed=wait_for_parse(future,on_wait)
        except Exception as exc:parsed=None;error=type(exc).__name__
        if parsed is not None:
            if parsed.fragments:
                db.execute(insert(DocumentFragment),[dict(document_id=doc.id,text=f.text,page_no=f.page_no,
                    dom_path=f.dom_path,table_no=f.table_no,row_no=f.row_no,bbox_json=f.bbox_json) for f in parsed.fragments])
            doc.parse_status = "parsed" if parsed.fragments else "unsupported"
            for warning in parsed.warnings: issue(db, batch_id, uuid, warning, kind + ": " + Path(name).name)
            db.add(ExtractionRun(document_id=doc.id, stage="parse", parser=kind,
                duration_ms=parsed.metrics.get("duration_ms", 0), cache_hit=parsed.metrics.get("cache_hit", False),
                status=doc.parse_status, metrics_json=json.dumps(parsed.metrics)))
        else:
            doc.parse_status = "failed"
            issue(db, batch_id, uuid, "PARSE_FAILED", kind + ": " + error)
            db.add(ExtractionRun(document_id=doc.id, stage="parse", parser=kind,
                duration_ms=round((time.perf_counter() - started) * 1000), cache_hit=False, status="failed"))
        db.commit()
    docs = db.scalars(select(SourceDocument).where(SourceDocument.batch_id == batch_id,
                        SourceDocument.source_uuid == uuid).order_by(SourceDocument.id)).all()
    fragments = db.scalars(select(DocumentFragment).where(DocumentFragment.document_id.in_([d.id for d in docs]))
                           .order_by(DocumentFragment.document_id, DocumentFragment.id)).all()
    text, selected_ids, cropped = locate_candidates(fragments, {d.id: d for d in docs}, settings.model_candidate_chars)
    if not text: raise ValueError("NO_PARSEABLE_EVIDENCE")
    if cropped: issue(db, batch_id, uuid, "CANDIDATES_CROPPED")
    db.commit()
    # Deterministic source recovery can inspect all parsed rows even when the
    # model prompt is cropped; every recovered value still cites stored evidence.
    return text, fragments, docs[0].id


def persist_extraction(db, batch_id, uuid, result, fragments, document_id, metrics):
    result, warnings = validate_extraction(result, fragments)
    evidence=evidence_index(fragments)
    for warning in sorted(set(warnings + metrics.get("validation_issues", []))): issue(db, batch_id, uuid, warning)
    for warning in result.warnings: issue(db, batch_id, uuid, "MODEL_WARNING", warning)
    orgs = {}
    def organization(name, role):
        if not name: return None
        if name not in orgs:
            existing = db.scalar(select(Organization).where(Organization.batch_id == batch_id,
                                                           Organization.canonical_name == name))
            if existing is None:
                existing = Organization(batch_id=batch_id, canonical_name=name, org_type=role)
                db.add(existing); db.flush()
                db.add(OrganizationAlias(organization_id=existing.id, raw_name=name,
                    normalized_name=name.strip(), source="exact", approved=True))
            orgs[name] = existing
        return orgs[name].id

    project = Project(batch_id=batch_id, source_uuid=uuid, raw_name=result.project_name,
        purchaser_org_id=organization(result.purchaser, "purchaser"), notice_type=result.notice_type)
    db.add(project); db.flush()
    for data in result.packages:
        package = ProcurementPackage(project_id=project.id, package_key=data.key, raw_name=data.name,
                                     mapping_status=data.mapping_status, status=data.status)
        db.add(package); db.flush()
        shared_amounts = {money_fen(a.amount_raw, a.amount_unit) for a in data.awards if a.amount_scope == "package"}
        shared_amounts.discard(None)
        if len(shared_amounts) == 1:
            package.award_amount_fen = next(iter(shared_amounts))
            package.award_amount_raw = next(a.amount_raw for a in data.awards if a.amount_scope == "package")
        elif len(shared_amounts) > 1:
            issue(db, batch_id, uuid, "PACKAGE_AMOUNT_CONFLICT")
        awards = {}
        for a in data.awards:
            if a.supplier in awards: continue
            obj = Award(package_id=package.id, supplier_org_id=organization(a.supplier, "supplier"),
                amount_fen=money_fen(a.amount_raw, a.amount_unit), amount_raw=a.amount_raw,
                amount_scope=a.amount_scope, is_joint=a.is_joint, evidence_id=select_evidence(a.supplier,a.evidence_ids,evidence))
            db.add(obj);db.flush();awards[a.supplier] = obj
            if a.amount_raw and obj.amount_fen is None: issue(db, batch_id, uuid, "AMOUNT_NOT_CALCULABLE")
        if package.award_amount_fen is None and data.awards and not shared_amounts:
            values = [a.amount_fen for a in awards.values()]
            if all(v is not None for v in values): package.award_amount_fen = sum(values)
        bidders = set()
        for b in data.bids:
            if b.name in bidders: continue
            bidders.add(b.name)
            db.add(BidParticipation(package_id=package.id, bidder_org_id=organization(b.name, "supplier"),
                result="winner" if b.name in awards else b.result, review_status=b.review_status,
                bid_amount_fen=money_fen(b.amount_raw, b.amount_unit), bid_amount_raw=b.amount_raw,
                score=b.score, rank=b.rank, evidence_id=select_evidence(b.name,b.evidence_ids,evidence)))
        for name, a in awards.items():
            if name not in bidders:
                db.add(BidParticipation(package_id=package.id, bidder_org_id=a.supplier_org_id,
                    result="winner", review_status="winner_inferred_participation", evidence_id=a.evidence_id))
        for item in data.items:
            qvalue, qunit = quantity(item.quantity_raw)
            award = awards.get(item.supplier)
            if award is None and len(awards) == 1: award = next(iter(awards.values()))
            obj = LineItem(package_id=package.id, award_id=award.id if award else None,
                raw_name=item.name, category=item.category, brand_raw=item.brand, model_raw=item.model,
                quantity_value=qvalue, quantity_unit=qunit, quantity_raw=item.quantity_raw,
                unit_price_fen=money_fen(item.unit_price_raw, item.amount_unit),
                unit_price_raw=item.unit_price_raw,price_amount_unit=item.amount_unit,
                total_price_fen=money_fen(item.total_price_raw, item.amount_unit),
                amount_raw=item.total_price_raw, record_type=item.record_type, evidence_id=select_evidence(item.name,item.evidence_ids,evidence,[item.model,item.brand,item.quantity_raw]))
            db.add(obj); db.flush()
            if item.manufacturer:
                db.add(ProductSupplier(line_item_id=obj.id, organization_id=organization(item.manufacturer, "manufacturer"),
                                       raw_name=item.manufacturer, relation_type="manufacturer"))
    db.add(ExtractionRun(document_id=document_id, stage="extract", model=metrics["model"],
        prompt_version=metrics["prompt_version"], duration_ms=metrics["duration_ms"], cache_hit=metrics["cache_hit"],
        status="completed", metrics_json=json.dumps(metrics, ensure_ascii=False)))
    db.add(AnnouncementResult(batch_id=batch_id, source_uuid=uuid, status="completed",
                               duration_ms=metrics["duration_ms"]))
    db.commit()
